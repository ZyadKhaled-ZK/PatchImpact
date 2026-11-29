"""Failure classification: regression vs pre-existing vs flaky vs unverified (FR-27, FR-28)."""

from __future__ import annotations

from typing import Callable

from ..models import ClassifiedResult, ImpactItem, TestCase, TestOutcome

RerunFn = Callable[[list[str]], dict[str, TestOutcome]]
BatchRerunFn = Callable[[list[str], int], dict[str, TestOutcome]]


def suspects_for(
    test: TestCase,
    impact_by_node: dict[str, ImpactItem],
    limit: int = 3,
) -> list[str]:
    scored = []
    for nid, strength in test.covers.items():
        item = impact_by_node.get(nid)
        if item is None:
            continue
        scored.append((strength * item.confidence, item.path))
    scored.sort(reverse=True)
    return [path for _, path in scored[:limit]]


def _first_line(text: str, limit: int = 300) -> str:
    line = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    return line[:limit]


def classify_results(
    tests: list[TestCase],
    base: dict[str, TestOutcome],
    head: dict[str, TestOutcome],
    impact_by_node: dict[str, ImpactItem],
    rerun: RerunFn | None = None,
    max_reruns: int = 2,
) -> list[ClassifiedResult]:
    results: list[ClassifiedResult] = []
    for test in tests:
        head_out = head.get(test.id)
        base_out = base.get(test.id)
        head_status = head_out.status if head_out else "not_run"
        base_status = base_out.status if base_out else "not_run"
        reruns = 0
        reasons: list[str] = []

        if head_status == "failed":
            if base_status == "failed":
                classification = "pre-existing"
                reasons.append("الاختبار كان فاشل على الـ base كمان — مش Regression")
            elif base_status == "not_run":
                classification = "unverified"
                reasons.append("الاختبار مش موجود على الـ base (جديد) — مفيش baseline للمقارنة")
            else:
                classification = "regression"
                reasons.append("نجح على الـ base وفشل على الـ head")
                if rerun is not None:
                    for attempt in range(1, max_reruns + 1):
                        reruns = attempt
                        retry = rerun([test.id])
                        outcome = retry.get(test.id)
                        if outcome is not None and outcome.status == "passed":
                            classification = "flaky"
                            reasons.append(f"نجح في إعادة المحاولة #{attempt} — Flaky")
                            break
                    if classification == "regression":
                        reasons.append(f"فشل {reruns} مرة إضافية — Regression مؤكد")
        elif head_status == "passed":
            if base_status == "failed":
                classification = "fixed"
                reasons.append("كان فاشل على الـ base وبقى ناجح — إصلاح")
            else:
                classification = "passed"
                reasons.append("نجح على الـ head")
        else:
            classification = "skipped"
            reasons.append(f"النتيجة على الـ head: {head_status}")

        message = ""
        stack = ""
        if head_status == "failed" and head_out is not None:
            message = _first_line(head_out.message)
            stack = head_out.stack_trace

        results.append(ClassifiedResult(
            test_id=test.id,
            base_status=base_status,
            head_status=head_status,
            classification=classification,
            reruns=reruns,
            duration=(head_out.duration if head_out else 0.0),
            message=message,
            stack_trace=stack,
            suspects=suspects_for(test, impact_by_node),
            reasons=reasons,
        ))
    return results


def classify_with_reruns(
    tests: list[TestCase],
    base: dict[str, TestOutcome],
    head: dict[str, TestOutcome],
    impact_by_node: dict[str, ImpactItem],
    run_batch: BatchRerunFn | None,
    max_reruns: int = 2,
) -> list[ClassifiedResult]:
    """Classify, then re-run *all* regression candidates in batches (FR-28).

    Batching matters: Unity takes ~30s to boot, so N single-test reruns would
    dominate the run time. One batch per attempt keeps the cost constant.
    """
    results = classify_results(tests, base, head, impact_by_node, rerun=None)
    if run_batch is None or max_reruns <= 0:
        return results

    by_id = {r.test_id: r for r in results}
    pending = [r.test_id for r in results if r.classification == "regression"]
    if not pending:
        return results

    for attempt in range(1, max_reruns + 1):
        if not pending:
            break
        outcomes = run_batch(pending, attempt)
        still_failing: list[str] = []
        for test_id in pending:
            outcome = outcomes.get(test_id)
            result = by_id[test_id]
            result.reruns = attempt
            if outcome is not None and outcome.status == "passed":
                result.classification = "flaky"
                result.reasons = [
                    "نجح على الـ base وفشل أول مرة على الـ head، "
                    f"لكنه نجح في إعادة المحاولة #{attempt} — Flaky"
                ]
            else:
                still_failing.append(test_id)
        pending = still_failing

    for test_id in pending:
        result = by_id[test_id]
        result.classification = "regression"
        result.reasons = [
            "نجح على الـ base وفشل على الـ head",
            f"فشل {max_reruns} إعادة تشغيل إضافية — Regression مؤكد",
        ]
    return results
