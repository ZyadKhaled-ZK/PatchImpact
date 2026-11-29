"""NUnit XML parsing and failure classification tests."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.models import ImpactItem  # noqa: E402
from patchimpact.models import TestCase as _TestCase  # noqa: E402
from patchimpact.models import TestOutcome as _TestOutcome  # noqa: E402

TestCase = _TestCase
TestOutcome = _TestOutcome
TestCase.__test__ = False
TestOutcome.__test__ = False
from patchimpact.results.classify import classify_results, classify_with_reruns  # noqa: E402
from patchimpact.results.nunit import parse_nunit  # noqa: E402


SAMPLE_XML = """<?xml version="1.0" encoding="utf-8"?>
<test-run result="Failed" total="3">
  <test-case fullname="Ns.A.Test1" result="Passed" duration="0.012" />
  <test-case fullname="Ns.A.Test2" result="Failed" duration="0.03">
    <failure><message>AssertionException: expected 1 but was 2</message>
    <stack-trace>at Ns.A.Test2()</stack-trace></failure>
  </test-case>
  <test-case classname="Ns.B" name="Test3" result="Skipped" />
</test-run>
"""


def test_parse_nunit(tmp_path: Path):
    path = tmp_path / "results.xml"
    path.write_text(SAMPLE_XML, encoding="utf-8")
    outcomes = parse_nunit(path)
    assert set(outcomes) == {"Ns.A.Test1", "Ns.A.Test2", "Ns.B.Test3"}
    assert outcomes["Ns.A.Test1"].status == "passed"
    assert outcomes["Ns.A.Test2"].status == "failed"
    assert "AssertionException" in outcomes["Ns.A.Test2"].message
    assert outcomes["Ns.B.Test3"].status == "skipped"


def test_parse_nunit_missing_file(tmp_path: Path):
    assert parse_nunit(tmp_path / "missing.xml") == {}


def _test(id: str = "T1") -> TestCase:
    return TestCase(id=id, name=id, class_name="C", namespace="Ns", assembly="A", path="t.cs")


def test_classify_regression():
    t = _test()
    base = {t.id: TestOutcome(t.id, "passed")}
    head = {t.id: TestOutcome(t.id, "failed")}
    results = classify_results([t], base, head, {})
    assert results[0].classification == "regression"


def test_classify_pre_existing():
    t = _test()
    base = {t.id: TestOutcome(t.id, "failed")}
    head = {t.id: TestOutcome(t.id, "failed")}
    results = classify_results([t], base, head, {})
    assert results[0].classification == "pre-existing"


def test_classify_unverified():
    t = _test()
    head = {t.id: TestOutcome(t.id, "failed")}
    results = classify_results([t], {}, head, {})
    assert results[0].classification == "unverified"


def test_classify_flaky_with_rerun():
    t = _test()
    base = {t.id: TestOutcome(t.id, "passed")}
    head = {t.id: TestOutcome(t.id, "failed")}

    def rerun(ids):
        return {t.id: TestOutcome(t.id, "passed")}

    results = classify_results([t], base, head, {}, rerun=rerun, max_reruns=1)
    assert results[0].classification == "flaky"
    assert results[0].reruns == 1


def test_classify_with_batched_reruns():
    t1, t2 = _test("T1"), _test("T2")
    base = {t.id: TestOutcome(t.id, "passed") for t in (t1, t2)}
    head = {t.id: TestOutcome(t.id, "failed") for t in (t1, t2)}
    batches = []

    def run_batch(ids, attempt):
        batches.append((list(ids), attempt))
        return {t1.id: TestOutcome(t1.id, "passed")}  # t2 keeps failing

    results = classify_with_reruns([t1, t2], base, head, {}, run_batch, max_reruns=2)
    by_id = {r.test_id: r for r in results}
    assert by_id[t1.id].classification == "flaky"
    assert by_id[t2.id].classification == "regression"
    assert by_id[t2.id].reruns == 2
    assert len(batches) == 2, "should stop batching once every flaky test passed"


def test_suspects_ranked_by_strength():
    t = _test()
    t.covers = {"a": 0.5, "b": 0.9}
    impact = {
        "a": ImpactItem("a", "script", "A", "a.cs", 0, 1.0, 1.0),
        "b": ImpactItem("b", "script", "B", "b.cs", 0, 1.0, 1.0),
    }
    base = {t.id: TestOutcome(t.id, "passed")}
    head = {t.id: TestOutcome(t.id, "failed")}
    results = classify_results([t], base, head, impact)
    assert results[0].suspects == ["b.cs", "a.cs"]
