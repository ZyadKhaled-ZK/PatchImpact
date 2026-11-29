"""Test-selection rules, fallback and test-gap detection."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.analysis.impact import ImpactAnalysis  # noqa: E402
from patchimpact.config import Config  # noqa: E402
from patchimpact.models import (  # noqa: E402
    ChangedFile, FallbackDecision, ImpactItem,
)
from patchimpact.models import TestCase as _TestCase  # noqa: E402

TestCase = _TestCase
TestCase.__test__ = False
from patchimpact.selection.selector import select_tests  # noqa: E402


class FakeIndex:
    def cstype_for_path(self, path):
        class _T:
            name = Path(path).stem
        return _T()


def _analysis(items=None, fallback=None) -> ImpactAnalysis:
    return ImpactAnalysis(
        items=items or [],
        fallback=fallback or FallbackDecision(),
        serialization=[],
        warnings=[],
    )


def _test(id="T1", covers=None) -> TestCase:
    return TestCase(
        id=id, name=id, class_name="C", namespace="Ns", assembly="A",
        path=f"Assets/Tests/{id}.cs",
        covers=covers or {},
    )


def test_selects_test_with_high_confidence_link():
    impact_item = ImpactItem(
        "script:Assets/Scripts/Core/Health.cs", "script", "Health",
        "Assets/Scripts/Core/Health.cs", 0, 1.0, 1.0, ["changed"],
    )
    t = _test(covers={"script:Assets/Scripts/Core/Health.cs": 1.0})
    result = select_tests(FakeIndex(), [t], _analysis([impact_item]), [], Config())
    assert [s.test.id for s in result.selected] == ["T1"]


def test_excludes_test_with_low_confidence():
    impact_item = ImpactItem(
        "script:Assets/Scripts/Core/Health.cs", "script", "Health",
        "Assets/Scripts/Core/Health.cs", 0, 1.0, 0.3, ["weak"],
    )
    t = _test(covers={"script:Assets/Scripts/Core/Health.cs": 1.0})
    result = select_tests(FakeIndex(), [t], _analysis([impact_item]), [], Config())
    assert result.selected == []
    assert len(result.excluded) == 1


def test_changed_test_always_selected():
    t = _test()
    changed = [ChangedFile(t.path, "modified", "script", is_test=True)]
    result = select_tests(FakeIndex(), [t], _analysis(), changed, Config())
    assert [s.test.id for s in result.selected] == ["T1"]


def test_fallback_selects_everything():
    fallback = FallbackDecision(triggered=True, reason="asmdef change", rule="asmdef_change")
    tests = [_test("T1"), _test("T2")]
    result = select_tests(FakeIndex(), tests, _analysis(fallback=fallback), [], Config())
    assert len(result.selected) == 2
    assert result.fallback.triggered


def test_test_gap_for_uncovered_changed_script():
    changed = [ChangedFile("Assets/Scripts/Gameplay/ComboSystem.cs", "added", "script")]
    result = select_tests(FakeIndex(), [], _analysis(), changed, Config())
    assert len(result.gaps) == 1
    assert result.gaps[0].path == "Assets/Scripts/Gameplay/ComboSystem.cs"
