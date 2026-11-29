"""Assembly definition parsing (FR-11)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

_COMMENT_RE = re.compile(r"//[^\n]*")


@dataclass
class AsmDef:
    name: str
    path: str
    references: list[str] = field(default_factory=list)   # names or GUID:<guid>
    include_platforms: list[str] = field(default_factory=list)
    precompiled_references: list[str] = field(default_factory=list)
    define_constraints: list[str] = field(default_factory=list)
    is_test_assembly: bool = False

    @property
    def directory(self) -> str:
        return self.path.rsplit("/", 1)[0] if "/" in self.path else ""


def parse_asmdef(path: str, text: str) -> AsmDef | None:
    cleaned = _COMMENT_RE.sub("", text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    name = str(data.get("name") or Path(path).stem)
    precompiled = [str(x) for x in data.get("precompiledReferences", []) or []]
    constraints = [str(x) for x in data.get("defineConstraints", []) or []]
    is_test = (
        "nunit.framework.dll" in precompiled
        or any("UNITY_INCLUDE_TESTS" in c for c in constraints)
        or name.lower().endswith((".tests", ".test", "tests"))
    )
    return AsmDef(
        name=name,
        path=path,
        references=[str(x) for x in data.get("references", []) or []],
        include_platforms=[str(x) for x in data.get("includePlatforms", []) or []],
        precompiled_references=precompiled,
        define_constraints=constraints,
        is_test_assembly=is_test,
    )


def parse_asmdef_file(path: Path, repo_root: Path) -> AsmDef | None:
    rel = path.relative_to(repo_root).as_posix()
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return parse_asmdef(rel, text)
