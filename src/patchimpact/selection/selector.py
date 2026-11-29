"""Test selection with explainability and safety fallback (FR-17..FR-20)."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..analysis.impact import ImpactAnalysis
from ..analysis.index import ProjectIndex, node_id
from ..config import Config
from ..models import (
    ChangedFile, ExcludedTest, FallbackDecision, TestCase, TestGap, TestSelection,
)


@dataclass
class SelectionResult:
    selected: list[TestSelection] = field(default_factory=list)
    excluded: list[ExcludedTest] = field(default_factory=list)
    gaps: list[TestGap] = field(default_factory=list)
    fallback: FallbackDecision = field(default_factory=FallbackDecision)
    warnings: list[str] = field(default_factory=list)


def select_tests(
    index: ProjectIndex,
    tests: list[TestCase],
    impact: ImpactAnalysis,
    changed: list[ChangedFile],
    cfg: Config,
) -> SelectionResult:
    result = SelectionResult(fallback=impact.fallback)
    impact_by_node = impact.by_node()
    threshold = cfg.analysis.confidence_threshold

    changed_tests = {
        c.path for c in changed
        if c.kind == "script" and c.is_test and c.status != "deleted"
    }
    changed_scripts = [
        c for c in changed
        if c.kind == "script" and not c.is_test and not c.ignored and c.status != "deleted"
    ]

    if result.fallback.triggered:
        reason = f"Fallback: {result.fallback.reason}"
        for test in tests:
            result.selected.append(TestSelection(
                test=test, priority=1.0, reason=reason,
                evidence=[f"rule={result.fallback.rule}"],
            ))
        return result

    for test in tests:
        if test.path in changed_tests:
            result.selected.append(TestSelection(
                test=test, priority=1.0,
                reason="الاختبار نفسه اتغيّر في الـ patch، فبيتشغّل دايمًا",
                evidence=["changed_test_file"],
            ))
            continue

        best_score = 0.0
        best_node: str | None = None
        for nid, strength in test.covers.items():
            item = impact_by_node.get(nid)
            if item is None:
                continue
            score = strength * item.confidence
            if score > best_score:
                best_score, best_node = score, nid

        if best_node is not None and best_score >= threshold:
            item = impact_by_node[best_node]
            link_reason = test.cover_reasons.get(best_node, "مرجع مباشر")
            result.selected.append(TestSelection(
                test=test,
                priority=round(best_score, 3),
                reason=(
                    f"اتختار لأن {link_reason}، و`{item.name}` متأثر بثقة "
                    f"{item.confidence:.2f} ({item.reasons[0]})"
                ),
                evidence=[best_node, *test.covers.keys()],
            ))
        else:
            if best_node is not None:
                item = impact_by_node[best_node]
                reason = (
                    f"ارتباط ضعيف: {best_score:.2f} < الحد {threshold:.2f} "
                    f"(`{item.name}`)"
                )
            elif test.covers:
                reason = "الاختبار مربوط بكود لم يتأثر بالتغييرات"
            else:
                reason = "مفيش أي مسار يربط الاختبار بالتغييرات"
            result.excluded.append(ExcludedTest(test_id=test.id, reason=reason))

    result.selected.sort(key=lambda s: (-s.priority, s.test.id))

    covered_nodes: set[str] = set()
    for test in tests:
        covered_nodes.update(test.covers.keys())
    for change in changed_scripts:
        nid = node_id("script", change.path)
        if nid not in covered_nodes:
            cstype = index.cstype_for_path(change.path)
            result.gaps.append(TestGap(
                node_id=nid,
                name=cstype.name if cstype else change.path,
                path=change.path,
                reason="الكود ده اتغيّر ومفيش أي اختبار بيغطيه",
            ))
    result.gaps.sort(key=lambda g: g.path)

    if not result.selected and changed_scripts:
        result.warnings.append(
            "مفيش اختبارات متأثرة — راجع الـ Test Gaps، ممكن التغيير مش متغطّى"
        )
    return result
