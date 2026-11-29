"""Script graph edge direction and transitive closure tests."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.analysis.index import ProjectIndex, build_index, node_id  # noqa: E402
from patchimpact.analysis.script_graph import ScriptGraph  # noqa: E402


def test_graph_builds_from_demo_project():
    project = ROOT / "demo" / "unity-project"
    index: ProjectIndex = build_index(project)
    graph = ScriptGraph(index)

    assert node_id("script", "Assets/Scripts/Unity/PlayerHealthBehaviour.cs") in graph.nodes
    assert node_id("prefab", "Assets/Prefabs/Player.prefab") in graph.nodes
    assert any(e.relation == "asset_ref" for e in graph.edges)


def test_closure_reaches_dependent_of_changed_script():
    project = ROOT / "demo" / "unity-project"
    index = build_index(project)
    graph = ScriptGraph(index)

    seed = node_id("script", "Assets/Scripts/Core/DamageCalculator.cs")
    combat = node_id("script", "Assets/Scripts/Gameplay/CombatResolver.cs")
    result = graph.closure({seed: 1.0}, max_depth=3)

    assert seed in result
    assert combat in result
    assert result[combat].confidence > 0.0
    assert result[combat].depth >= 1


def test_closure_respects_max_depth():
    project = ROOT / "demo" / "unity-project"
    index = build_index(project)
    graph = ScriptGraph(index)
    seed = node_id("script", "Assets/Scripts/Core/DamageCalculator.cs")

    shallow = graph.closure({seed: 1.0}, max_depth=0)
    deep = graph.closure({seed: 1.0}, max_depth=3)
    assert len(shallow) == 1
    assert len(deep) > len(shallow)


def test_asset_change_reaches_its_script():
    project = ROOT / "demo" / "unity-project"
    index = build_index(project)
    graph = ScriptGraph(index)
    prefab = node_id("prefab", "Assets/Prefabs/Player.prefab")
    script = node_id("script", "Assets/Scripts/Unity/PlayerHealthBehaviour.cs")

    # Prefab depends on script; changing the prefab must reach the script via seed.
    deps = graph.dependencies(prefab)
    assert any(e.dst == script for e in deps)
