"""Governance rails: typed decision ledger, permission gate, human escalation.

The hackathon brief asks for *bounded decisions with visible consequences*.
PatchImpact's static analyser owns scope/selection/classification; the LLM is
confined to prose. Every consequential step is recorded here with its inputs,
the rule that fired, who made the call, a confidence value and the side effect.
Nothing is written to GitHub without passing `PermissionGate`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import IssueDraft, jsonable, now_iso


@dataclass
class Decision:
    """One atomic, inspectable decision in the run's decision graph."""

    kind: str                         # state | scope | fallback | selection | runner | classification | narration | permission | publication
    rule: str                         # deterministic rule / config key that produced it
    actor: str = "static"             # static | rule | llm | human
    inputs: dict[str, Any] = field(default_factory=dict)
    output: dict[str, Any] = field(default_factory=dict)
    confidence: float | None = None
    evidence: list[str] = field(default_factory=list)
    escalated: bool = False           # human should look at this decision
    side_effect: str = "none"         # none | dry-run | github:create_issue | github:comment
    id: int = 0
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return jsonable(self)


class DecisionLedger:
    """Append-only-in-memory ledger, flushed to `decisions.jsonl` at run end."""

    def __init__(self) -> None:
        self._items: list[Decision] = []

    def record(self, **kwargs: Any) -> Decision:
        decision = Decision(id=len(self._items) + 1, **kwargs)
        self._items.append(decision)
        return decision

    def extend(self, decisions: list[Decision]) -> None:
        """Append pre-built decisions (e.g. from the permission gate)."""
        for decision in decisions:
            decision.id = len(self._items) + 1
            self._items.append(decision)

    @property
    def items(self) -> list[Decision]:
        return list(self._items)

    def records(self) -> list[dict[str, Any]]:
        return [d.to_dict() for d in self._items]

    def escalations(self) -> list[Decision]:
        return [d for d in self._items if d.escalated]

    def flush(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(d.to_dict(), ensure_ascii=False) for d in self._items]
        path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return path


@dataclass
class PermissionGate:
    """Bounds side effects: explicit opt-in, correct mode/repo/token, issue cap."""

    max_issues: int = 10
    live_optin: bool = False
    mode: str = "local"
    repo: str = ""
    token_available: bool = False

    def authorize(
        self, drafts: list[IssueDraft], requested_live: bool,
    ) -> tuple[list[IssueDraft], list[Decision], bool]:
        """Return (allowed drafts, decisions, live_allowed)."""
        decisions: list[Decision] = []
        denials: list[Decision] = []

        # Collect every violation so the audit shows the full permission picture,
        # not just the first rule that happened to fire.
        if requested_live and not self.live_optin:
            denials.append(self._deny(
                "live-issues-require-optin",
                "النشر الحقيقي محتاج `--live-issues` صريح (أو github.allow_live_issues)",
                {"requested": "github:create_issue", "optin": self.live_optin},
                {"live": False},
            ))
        if requested_live and self.mode != "github":
            denials.append(self._deny(
                "github-mode-required", "mode لازم يكون github قبل النشر الحقيقي",
                {"mode": self.mode}, {"live": False},
            ))
        if requested_live and not self.repo:
            denials.append(self._deny(
                "github-repo-required", "github.repo مش متحدد",
                {"repo": self.repo}, {"live": False},
            ))
        if requested_live and not self.token_available:
            denials.append(self._deny(
                "github-token-required", "GITHUB_TOKEN غير متاح",
                {"token_env_seen": False}, {"live": False},
            ))
        live = requested_live and not denials
        decisions.extend(denials)

        allowed = list(drafts[: max(0, self.max_issues)])
        if len(drafts) > len(allowed):
            decisions.append(self._deny(
                "issue-cap",
                f"تم تقييد النشر إلى {self.max_issues} issues في التشغيل الواحد",
                {"drafts": len(drafts), "max_issues": self.max_issues},
                {"published": len(allowed), "dropped": len(drafts) - len(allowed)},
            ))

        for draft in allowed:
            decisions.append(Decision(
                kind="publication",
                rule="issue-fingerprint-dedup+permission-gate",
                actor="rule",
                inputs={"title": draft.title, "labels": list(draft.labels)},
                output={"test_id": draft.test_id, "classification": draft.classification},
                confidence=1.0,
                evidence=[draft.fingerprint],
                escalated=draft.classification in {"unverified", "build-failure"},
                side_effect="github:create_issue" if live else "dry-run",
            ))
        return allowed, decisions, live

    @staticmethod
    def _deny(rule: str, reason: str, inputs: dict[str, Any], output: dict[str, Any]) -> Decision:
        return Decision(
            kind="permission", rule=rule, actor="rule",
            inputs=inputs, output={**output, "reason": reason},
            confidence=1.0, escalated=True, side_effect="none",
        )


def render_audit(ledger: DecisionLedger, run: Any = None) -> str:
    """Human-readable decision log — the audit artefact judges can inspect."""
    lines = ["# PatchImpact — سجل القرارات\n"]
    if run is not None:
        lines += [
            f"- **Run:** `{run.run_id}`",
            f"- **Base → Head:** `{run.base_sha[:10]}` → `{run.head_sha[:10]}`",
            f"- **Status:** {run.status}",
        ]
    lines += [
        f"- **Decisions:** {len(ledger.items)}",
        f"- **Escalations:** {len(ledger.escalations())}",
        "",
        "> كل قرار مسجّل بـ: المدخلات، القاعدة، صانع القرار، الثقة، الأثر الجانبي.",
        "> الـ LLM مسموح له بالكتابة فقط؛ اختيار الاختبارات ونشر الـ issues قرارات ثابتة.",
        "",
        "| # | النوع | القاعدة | الصانع | الثقة | تصعيد | الأثر |",
        "|---|---|---|---|---|---|---|",
    ]
    for d in ledger.items:
        conf = f"{d.confidence:.2f}" if d.confidence is not None else "—"
        lines.append(
            f"| {d.id} | {d.kind} | {d.rule} | {d.actor} | {conf} | "
            f"{'نعم' if d.escalated else 'لا'} | {d.side_effect} |"
        )
    lines += ["", "## التفاصيل", ""]
    for d in ledger.items:
        payload = json.dumps(
            {"inputs": d.inputs, "output": d.output, "evidence": d.evidence},
            ensure_ascii=False,
        )[:900]
        lines += [
            f"### #{d.id} — {d.kind}  ",
            f"- **القاعدة:** `{d.rule}`  ",
            f"- **الصانع:** `{d.actor}`  ",
            f"- **البيانات:** `{payload}`",
            "",
        ]
    return "\n".join(lines) + "\n"
