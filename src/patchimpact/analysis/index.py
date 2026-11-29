"""Project indexing: one pass over a working tree, everything the analysers need."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from ..logging import Logger
from ..models import TestCase
from ..unity.asmdef import AsmDef, parse_asmdef_file
from ..unity.assets import UnityAsset, parse_unity_asset_file
from ..unity.csharp import CSType, CSFile, parse_csharp_file
from ..unity.meta import read_guid, scan_meta
from ..unity.serialization import SerializationIssue, check_asset

SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "Library", "Temp", "Logs", "obj",
    "Build", "Builds", "node_modules", "runs", ".idea", ".vs", ".github",
}

MAX_FILES = 50_000


def node_id(kind: str, path: str) -> str:
    return f"{kind}:{path}"


@dataclass
class ProjectIndex:
    root: Path
    scripts: dict[str, CSFile] = field(default_factory=dict)
    types: dict[str, CSType] = field(default_factory=dict)          # simple name
    types_by_full: dict[str, CSType] = field(default_factory=dict)  # Namespace.Name
    assets: dict[str, UnityAsset] = field(default_factory=dict)
    asmdefs: dict[str, AsmDef] = field(default_factory=dict)        # assembly name
    guid_to_asset: dict[str, str] = field(default_factory=dict)
    asset_to_guid: dict[str, str] = field(default_factory=dict)
    script_assets: dict[str, set[str]] = field(default_factory=dict)
    asset_scripts: dict[str, set[str]] = field(default_factory=dict)
    assembly_of: dict[str, str] = field(default_factory=dict)       # script path -> asm name
    tests: list[TestCase] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    # -- lookups ---------------------------------------------------------- #
    def cstype_for_path(self, path: str) -> CSType | None:
        file = self.scripts.get(path)
        if file and file.types:
            return file.types[0]
        return None

    def script_path_for_type(self, name: str) -> str | None:
        t = self.types.get(name)
        return t.path if t else None

    def assembly_for(self, script_path: str) -> str:
        return self.assembly_of.get(script_path, "Assembly-CSharp")

    def is_test_script(self, path: str) -> bool:
        asm = self.asmdefs.get(self.assembly_for(path))
        if asm is not None and asm.is_test_assembly:
            return True
        return "/tests/" in f"/{path.lower()}" or "/test/" in f"/{path.lower()}"

    def resolve_script_guid(self, guid: str) -> tuple[str, CSType] | None:
        asset = self.guid_to_asset.get(guid.lower())
        if not asset:
            return None
        cstype = self.cstype_for_path(asset)
        if cstype is None:
            return None
        return asset, cstype

    def assets_using_script(self, script_path: str) -> set[str]:
        return self.script_assets.get(script_path, set())

    def scripts_in_assembly(self, assembly: str) -> set[str]:
        return {p for p, a in self.assembly_of.items() if a == assembly}

    def serialization_issues(self, asset_path: str) -> list[SerializationIssue]:
        asset = self.assets.get(asset_path)
        if asset is None:
            return []
        return check_asset(asset, self.resolve_script_guid)


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #

def _iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            if name.startswith("."):
                continue
            files.append(Path(dirpath) / name)
            if len(files) > MAX_FILES:
                return files
    return files


def build_index(root: str | Path, logger: Logger | None = None) -> ProjectIndex:
    root = Path(root).resolve()
    index = ProjectIndex(root=root)
    files = _iter_files(root)

    cs_files: list[Path] = []
    asset_files: list[Path] = []
    asmdef_files: list[Path] = []
    meta_files: list[Path] = []

    for path in files:
        suffix = path.suffix.lower()
        if suffix == ".cs":
            cs_files.append(path)
        elif suffix in {".prefab", ".unity", ".asset"}:
            asset_files.append(path)
        elif suffix == ".asmdef":
            asmdef_files.append(path)
        elif suffix == ".meta":
            meta_files.append(path)

    # 1. GUID map -------------------------------------------------------- #
    for meta in meta_files:
        guid = read_guid(meta)
        if not guid:
            continue
        asset_rel = meta.relative_to(root).as_posix()[: -len(".meta")]
        index.guid_to_asset[guid] = asset_rel
        index.asset_to_guid[asset_rel] = guid

    # 2. assemblies ------------------------------------------------------ #
    for asm_path in asmdef_files:
        asm = parse_asmdef_file(asm_path, root)
        if asm is None:
            index.warnings.append(f"asmdef غير صالح: {asm_path.relative_to(root).as_posix()}")
            continue
        index.asmdefs[asm.name] = asm

    # 3. C# files -------------------------------------------------------- #
    partial: dict[str, CSType] = {}
    for cs_path in cs_files:
        parsed = parse_csharp_file(cs_path, root)
        index.scripts[parsed.path] = parsed
        if parsed.has_error:
            index.warnings.append(f"parse errors in {parsed.path}")
        for cstype in parsed.types:
            key = cstype.full_name
            if key in partial:
                _merge_partial(partial[key], cstype)
                continue
            partial[key] = cstype
            index.types_by_full[key] = cstype
            index.types.setdefault(cstype.name, cstype)

    # 4. assembly assignment --------------------------------------------- #
    asm_dirs = sorted(
        (a for a in index.asmdefs.values()),
        key=lambda a: len(a.directory), reverse=True,
    )
    for script_path in index.scripts:
        assigned = "Assembly-CSharp"
        for asm in asm_dirs:
            if asm.directory and script_path.startswith(asm.directory + "/"):
                assigned = asm.name
                break
            if not asm.directory:
                assigned = asm.name
        index.assembly_of[script_path] = assigned

    # 5. Unity assets ---------------------------------------------------- #
    for asset_path in asset_files:
        asset = parse_unity_asset_file(asset_path, root)
        index.assets[asset.path] = asset
        for guid in asset.script_guids:
            script_path = index.guid_to_asset.get(guid)
            if not script_path:
                continue
            index.asset_scripts.setdefault(asset.path, set()).add(script_path)
            index.script_assets.setdefault(script_path, set()).add(asset.path)

    if logger:
        logger.debug(
            f"indexed {len(index.scripts)} scripts, {len(index.assets)} assets, "
            f"{len(index.asmdefs)} assemblies, {len(index.guid_to_asset)} guids"
        )
    return index


def _merge_partial(target: CSType, extra: CSType) -> None:
    known_fields = {f.name for f in target.fields}
    target.fields.extend(f for f in extra.fields if f.name not in known_fields)
    known_methods = {m.name for m in target.methods}
    target.methods.extend(m for m in extra.methods if m.name not in known_methods)
    target.identifiers |= extra.identifiers
    for base in extra.bases:
        if base not in target.bases:
            target.bases.append(base)
