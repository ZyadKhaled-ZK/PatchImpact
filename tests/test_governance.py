"""Governance tests: decision ledger, bounded permissions, escalation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.governance import PermissionGate, render_audit  # noqa: E402
from patchimpact.governance import DecisionLedger  # noqa: E402
from patchimpact.models import IssueDraft  # noqa: E402


def _draft(name: str = "Ns.Tests.A", classification: str = "regression") -> IssueDraft:
    return IssueDraft(
        fingerprint="f" * 32,
        title=f"[{classification}] {name}",
        body="body",
        labels=["patchimpact", classification],
        test_id=name,
        classification=classification,
    )


def test_ledger_records_ids_and_flushes_jsonl(tmp_path: Path):
    ledger = DecisionLedger()
    first = ledger.record(kind="scope", rule="classify_path", confidence=1.0,
                          inputs={"changed": 2}, output={"relevant": 1})
    second = ledger.record(kind="selection", rule="threshold", escalated=True,
                           inputs={"threshold": 0.5}, side_effect="dry-run")
    assert (first.id, second.id) == (1, 2)

    path = ledger.flush(tmp_path / "decisions.jsonl")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [r["kind"] for r in rows] == ["scope", "selection"]
    assert rows[1]["escalated"] is True
    assert rows[0]["inputs"] == {"changed": 2}

    audit = render_audit(ledger)
    assert "سجل القرارات" in audit
    assert "classify_path" in audit
    assert "**Escalations:** 1" in audit


def test_gate_allows_dry_run_without_optin():
    gate = PermissionGate()
    allowed, decisions, live = gate.authorize([_draft()], requested_live=False)
    assert len(allowed) == 1
    assert live is False
    assert decisions[0].kind == "publication"
    assert decisions[0].side_effect == "dry-run"
    assert decisions[0].escalated is False


def test_gate_blocks_live_without_explicit_optin():
    gate = PermissionGate(mode="github", repo="o/r", token_available=True)
    allowed, decisions, live = gate.authorize([_draft()], requested_live=True)
    assert live is False
    assert allowed  # still published as a dry run
    assert decisions[0].kind == "permission"
    assert decisions[0].rule == "live-issues-require-optin"
    assert decisions[0].escalated is True
    assert any(d.rule == "issue-fingerprint-dedup+permission-gate" and d.side_effect == "dry-run"
               for d in decisions)


def test_gate_checks_mode_repo_and_token():
    gate = PermissionGate(live_optin=True, mode="local", repo="", token_available=False)
    _, decisions, live = gate.authorize([_draft()], requested_live=True)
    assert live is False
    assert {d.rule for d in decisions} >= {
        "github-mode-required", "github-repo-required", "github-token-required",
    }


def test_gate_allows_fully_opted_in_live_publication():
    gate = PermissionGate(live_optin=True, mode="github", repo="o/r", token_available=True)
    allowed, decisions, live = gate.authorize([_draft()], requested_live=True)
    assert live is True
    assert len(allowed) == 1
    pub = next(d for d in decisions if d.kind == "publication")
    assert pub.side_effect == "github:create_issue"
    assert pub.confidence == 1.0
    assert pub.evidence == ["f" * 32]


def test_gate_caps_issue_count():
    gate = PermissionGate(max_issues=2)
    drafts = [_draft(f"T{i}") for i in range(5)]
    allowed, decisions, live = gate.authorize(drafts, requested_live=False)
    assert len(allowed) == 2
    assert live is False
    cap = next(d for d in decisions if d.rule == "issue-cap")
    assert cap.escalated is True
    assert cap.output["dropped"] == 3


def test_gate_escalates_unverified_and_build_failure():
    gate = PermissionGate()
    drafts = [_draft(classification="unverified"), _draft(classification="build-failure")]
    _, decisions, _ = gate.authorize(drafts, requested_live=False)
    publications = [d for d in decisions if d.kind == "publication"]
    assert len(publications) == 2
    assert all(d.escalated for d in publications)
