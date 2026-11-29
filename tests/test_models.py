"""Tests for the shared data model and helpers."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.models import ChangedFile, classify_path, dedupe, dumps, jsonable  # noqa: E402


def test_classify_path_scripts_and_assets():
    assert classify_path("Assets/Scripts/Core/Health.cs") == "script"
    assert classify_path("Assets/Prefabs/Player.prefab") == "prefab"
    assert classify_path("Assets/Scenes/Main.unity") == "scene"
    assert classify_path("Assets/Scripts/Core/PatchImpact.Core.asmdef") == "asmdef"
    assert classify_path("Assets/Scripts/Core/Health.cs.meta") == "script"
    assert classify_path("ProjectSettings/ProjectVersion.txt") == "settings"
    assert classify_path("Packages/manifest.json") == "settings"
    assert classify_path("README.md") == "other"


def test_changed_file_asset_path_strips_meta():
    changed = ChangedFile(
        path="Assets/Scripts/Core/Health.cs.meta",
        status="modified",
        kind="script",
    )
    assert changed.asset_path == "Assets/Scripts/Core/Health.cs"


def test_dedupe_preserves_order():
    assert dedupe(["a", "b", "a", "c", "b"]) == ["a", "b", "c"]


def test_jsonable_handles_dataclasses_and_sets():
    value = {
        "changed": [ChangedFile(path="a.cs", status="added", kind="script")],
        "tags": {"b", "a"},
    }
    result = jsonable(value)
    assert result["changed"][0]["path"] == "a.cs"
    assert result["tags"] == ["a", "b"]


def test_dumps_is_unicode_safe():
    text = dumps({"msg": "الاختبار نجح"})
    assert "الاختبار نجح" in text
