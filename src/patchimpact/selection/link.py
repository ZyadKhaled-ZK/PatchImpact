"""Link tests to production code (FR-16).

Three signals, in decreasing order of trust:
  * coverage map (optional, 0.95)
  * direct references inside the test method (0.85)
  * class-level references (0.60)
  * naming convention `FooTests` <-> `Foo` (0.50)
"""

from __future__ import annotations

import json
from pathlib import Path

from ..analysis.index import ProjectIndex, node_id
from ..config import Config
from ..models import TestCase

STRENGTH_COVERAGE = 0.95
STRENGTH_DIRECT = 0.85
STRENGTH_CLASS = 0.60
STRENGTH_NAMING = 0.50


def _load_coverage_map(cfg: Config, repo: Path) -> dict[str, list[str]]:
    if not cfg.selection.coverage_map:
        return {}
    path = Path(cfg.selection.coverage_map)
    if not path.is_absolute():
        path = repo / path
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): [str(v) for v in vals] for k, vals in data.items() if isinstance(vals, list)}


def _naming_candidates(class_name: str) -> list[str]:
    names = [class_name]
    for suffix in ("Tests", "Test", "Spec", "Specs"):
        if class_name.endswith(suffix) and len(class_name) > len(suffix):
            names.append(class_name[: -len(suffix)])
    return names


def link_tests(index: ProjectIndex, tests: list[TestCase], cfg: Config) -> list[TestCase]:
    coverage = _load_coverage_map(cfg, index.root)
    for test in tests:
        covers: dict[str, float] = {}
        reasons: dict[str, str] = {}

        def add(type_name: str, strength: float, reason: str) -> None:
            cstype = index.types.get(type_name)
            if cstype is None:
                return
            nid = node_id("script", cstype.path)
            if strength > covers.get(nid, 0.0):
                covers[nid] = strength
                reasons[nid] = reason

        for ident in sorted(test.identifiers):
            if ident in index.types:
                add(ident, STRENGTH_DIRECT, f"`{test.name}` بيستخدم `{ident}` مباشرة")

        for ident in sorted(test.class_identifiers - test.identifiers):
            if ident in index.types:
                add(ident, STRENGTH_CLASS, f"`{test.class_name}` بيعتمد على `{ident}`")

        if cfg.selection.naming_convention:
            for candidate in _naming_candidates(test.class_name):
                if candidate in index.types:
                    add(candidate, STRENGTH_NAMING,
                        f"اتفاقية التسمية: `{test.class_name}` ↔ `{candidate}`")
                    break

        for path in coverage.get(test.id, []):
            nid = node_id("script", path)
            if index.cstype_for_path(path) is None:
                continue
            if STRENGTH_COVERAGE > covers.get(nid, 0.0):
                covers[nid] = STRENGTH_COVERAGE
                reasons[nid] = f"Coverage مسجّل: `{test.id}` لمس `{path}`"

        test.covers = covers
        test.cover_reasons = reasons
    return tests
