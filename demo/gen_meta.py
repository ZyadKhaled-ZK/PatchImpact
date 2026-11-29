#!/usr/bin/env python3
"""Generate deterministic `.meta` files for the demo Unity project.

Unity needs a `.meta` next to every asset, and PatchImpact needs the GUIDs to be
stable across the demo scenarios. Deriving the GUID from the asset path makes
the whole fixture reproducible: delete every `.meta`, re-run, get the same graph.
"""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

TOKEN_RE = re.compile(r"__GUID__([^_]+?)__")
DEFAULT_PROJECT = Path(__file__).resolve().parent / "unity-project"


def guid_for(rel_path: str) -> str:
    return hashlib.md5(rel_path.encode("utf-8")).hexdigest()


def meta_content(rel_path: str, is_dir: bool) -> str:
    guid = guid_for(rel_path)
    header = f"fileFormatVersion: 2\nguid: {guid}\n"
    if is_dir:
        return header + (
            "folderAsset: yes\n"
            "DefaultImporter:\n"
            "  externalObjects: {}\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
    if rel_path.endswith(".cs"):
        return header + (
            "MonoImporter:\n"
            "  externalObjects: {}\n"
            "  serializedVersion: 2\n"
            "  defaultReferences: []\n"
            "  executionOrder: 0\n"
            "  icon: {instanceID: 0}\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
    if rel_path.endswith(".asmdef"):
        return header + (
            "AssemblyDefinitionImporter:\n"
            "  externalObjects: {}\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
    if rel_path.endswith((".prefab", ".unity", ".asset")):
        return header + (
            "NativeFormatImporter:\n"
            "  externalObjects: {}\n"
            "  mainObjectFileID: 100100000\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
    return header + (
        "DefaultImporter:\n"
        "  externalObjects: {}\n"
        "  userData: \n"
        "  assetBundleName: \n"
        "  assetBundleVariant: \n"
    )


def ensure_metas(project: Path) -> int:
    assets = project / "Assets"
    if not assets.exists():
        raise SystemExit(f"no Assets folder in {project}")
    created = 0
    for path in [assets, *sorted(assets.rglob("*"))]:
        if path.name.endswith(".meta"):
            continue
        rel = path.relative_to(project).as_posix()
        if path.is_dir() and path.name.startswith("."):
            continue
        meta = path.with_name(path.name + ".meta")
        if meta.exists():
            continue
        meta.write_text(meta_content(rel, path.is_dir()), encoding="utf-8")
        created += 1
    return created


def resolve_tokens(project: Path) -> int:
    replaced = 0
    for path in sorted((project / "Assets").rglob("*")):
        if path.suffix not in {".prefab", ".unity", ".asset"}:
            continue
        text = path.read_text(encoding="utf-8")
        if "__GUID__" not in text:
            continue

        def _sub(match: re.Match[str]) -> str:
            target = match.group(1)
            return guid_for(f"Assets/{target}" if not target.startswith("Assets/") else target)

        path.write_text(TOKEN_RE.sub(_sub, text), encoding="utf-8")
        replaced += 1
    return replaced


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=str(DEFAULT_PROJECT))
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    project = Path(args.project).resolve()
    created = ensure_metas(project)
    replaced = resolve_tokens(project)
    if not args.quiet:
        print(f"meta: {created} created, {replaced} asset(s) with resolved GUIDs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
