"""Unity-specific parser tests: C#, meta GUIDs, asmdef, prefab serialization."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.analysis.index import build_index  # noqa: E402
from patchimpact.selection.discover import discover_tests  # noqa: E402
from patchimpact.unity.asmdef import parse_asmdef_file  # noqa: E402
from patchimpact.unity.csharp import parse_csharp_file  # noqa: E402
from patchimpact.unity.meta import read_guid  # noqa: E402


def test_parse_csharp_extracts_types_and_methods(tmp_path: Path):
    path = tmp_path / "Health.cs"
    path.write_text(
        "namespace Ns.Core {\n"
        "  public class Health {\n"
        "    public int Current { get; private set; }\n"
        "    public void Damage(int amount) { }\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    csf = parse_csharp_file(path, tmp_path)
    assert csf.types
    assert csf.types[0].name == "Health"
    assert any(m.name == "Damage" for m in csf.types[0].methods)


def test_parse_csharp_detects_test_attributes(tmp_path: Path):
    path = tmp_path / "HealthTests.cs"
    path.write_text(
        "using NUnit.Framework;\n"
        "namespace Ns.Tests {\n"
        "  public class HealthTests {\n"
        "    [Test] public void Damage_Works() { }\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    csf = parse_csharp_file(path, tmp_path)
    test_methods = [m for t in csf.types for m in t.methods if m.is_test]
    assert any(m.name == "Damage_Works" for m in test_methods)


def test_read_guid(tmp_path: Path):
    path = tmp_path / "Health.cs.meta"
    guid = "a" * 32
    path.write_text(f"fileFormatVersion: 2\nguid: {guid}\n", encoding="utf-8")
    assert read_guid(path) == guid


def test_parse_asmdef(tmp_path: Path):
    path = tmp_path / "Gameplay.asmdef"
    path.write_text(
        '{"name": "Gameplay", "references": ["Core"], "includePlatforms": ["Editor"]}',
        encoding="utf-8",
    )
    asm = parse_asmdef_file(path, tmp_path)
    assert asm.name == "Gameplay"
    assert "Core" in asm.references


def test_demo_index_has_27_tests_and_serialization_links():
    project = ROOT / "demo" / "unity-project"
    index = build_index(project)
    assert len(discover_tests(index)) == 27
    assert index.asset_scripts.get("Assets/Prefabs/Player.prefab")
    assert index.resolve_script_guid("6128752c324b4bd33ea9593bf7f9275c") is not None
