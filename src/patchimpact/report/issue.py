"""Issue drafting, deduplication and creation (FR-30..FR-33)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..github.client import FINGERPRINT_MARKER, GitHubClient
from ..logging import Logger
from ..models import ClassifiedResult, IssueDraft, Plan, RunRecord
from ..storage import RunStore
from .fingerprint import fingerprint
from .llm import IssueSummary, LLMReporter, template_summary


class IssueRegistry:
    """Local fingerprint -> issue index.

    Makes deduplication observable (and testable) in dry-run mode, and acts as a
    fallback when the GitHub search API is rate limited.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._data: dict[str, dict[str, Any]] = {}
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self._data = {str(k): v for k, v in loaded.items() if isinstance(v, dict)}
            except (OSError, json.JSONDecodeError):
                self._data = {}

    def get(self, fp: str) -> dict[str, Any] | None:
        return self._data.get(fp)

    def put(self, fp: str, record: dict[str, Any]) -> None:
        self._data[fp] = record
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )


def build_payload(run: RunRecord, plan: Plan, result: ClassifiedResult) -> dict[str, Any]:
    impact_reasons = []
    for path in result.suspects:
        for item in plan.impact:
            if item.path == path:
                impact_reasons.append({
                    "name": item.name,
                    "path": item.path,
                    "confidence": item.confidence,
                    "reason": item.reasons[0] if item.reasons else "",
                })
                break
    return {
        "repo": run.repo,
        "base_sha": run.base_sha,
        "head_sha": run.head_sha,
        "test_id": result.test_id,
        "classification": result.classification,
        "base_status": result.base_status,
        "head_status": result.head_status,
        "failure_message": (result.message or "")[:600],
        "stack_trace_head": "\n".join((result.stack_trace or "").splitlines()[:12])[:1500],
        "suspects": result.suspects,
        "suspect_details": impact_reasons,
        "changed_files": [
            {"path": c.path, "kind": c.kind, "status": c.status}
            for c in plan.changed if not c.ignored
        ][:25],
        "impact_names": [i.name for i in plan.impact[:12]],
    }


def render_issue_body(
    run: RunRecord,
    plan: Plan,
    result: ClassifiedResult,
    summary: IssueSummary,
    fp: str,
) -> str:
    suspects = "\n".join(f"- `{s}`" for s in result.suspects) or "- غير معروف"
    impact_lines = "\n".join(
        f"- `{item.name}` (`{item.path}`) — ثقة {item.confidence:.2f}: "
        f"{item.reasons[0] if item.reasons else ''}"
        for item in plan.impact[:8]
    ) or "- لا يوجد"
    stack = (result.stack_trace or "").strip()[:4000] or "(لا يوجد stack trace)"
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(summary.next_steps, 1)) or "1. راجع الـ diff"
    repro = (
        f"patchimpact run --repo . --base {run.base_sha[:10]} --head {run.head_sha[:10]}"
    )
    return f"""{FINGERPRINT_MARKER.format(fp=fp)}
## ملخص
{summary.summary}

## تفاصيل الفشل
| البند | القيمة |
|---|---|
| الاختبار | `{result.test_id}` |
| التصنيف | **{result.classification}** |
| base | {result.base_status} |
| head | {result.head_status} |
| إعادات للتأكد | {result.reruns} |
| الـ commit | `{run.head_sha}` |

## الملفات المشتبه فيها
{suspects}

## الأثر الذي رشّح الاختبار
{impact_lines}

## رسالة الفشل
```
{(result.message or "")[:1500]}
```

## Stack Trace
```
{stack}
```

## السبب المحتمل (اقتراح آلي — مش تأكيد)
{summary.likely_cause}

_درجة ثقة الاقتراح: {summary.confidence} · المصدر: {summary.source}_

## خطوات إعادة الإنتاج
{steps}

```bash
{repro}
```

---
_اتولّد آلياً بواسطة PatchImpact. اختيار الاختبارات تم بتحليل ثابت (Static Graph)، والـ LLM كتب الملخص فقط._
"""




def build_drafts(
    run: RunRecord,
    plan: Plan,
    llm: LLMReporter | None,
    logger: Logger | None = None,
) -> tuple[list[IssueDraft], bool]:
    """One draft per regression / unverified failure. Returns (drafts, llm_degraded)."""
    drafts: list[IssueDraft] = []
    degraded = False
    for result in run.results:
        if result.classification not in {"regression", "unverified"}:
            continue
        payload = build_payload(run, plan, result)
        summary: IssueSummary | None = None
        if llm is not None and llm.available:
            try:
                summary = llm.summarize(payload)
            except Exception as exc:  # LLMError and anything unexpected
                if logger:
                    logger.warn(f"LLM failed for {result.test_id}: {exc}")
                degraded = True
        if summary is None:
            summary = template_summary(payload)
            degraded = True

        fp = fingerprint(
            result.test_id, result.classification, result.message, result.suspects
        )
        label = "regression" if result.classification == "regression" else "needs-triage"
        labels = ["patchimpact", label]
        if summary.source == "template":
            labels.append("needs-summary")
        title = f"[{result.classification}] {result.test_id}"
        if result.suspects:
            title += f" — {result.suspects[0].rsplit('/', 1)[-1]}"
        drafts.append(IssueDraft(
            fingerprint=fp,
            title=title,
            body=render_issue_body(run, plan, result, summary, fp),
            labels=labels,
            test_id=result.test_id,
            classification=result.classification,
        ))
    return drafts, degraded


def build_failure_draft(run: RunRecord, plan: Plan, message: str, output: str) -> IssueDraft:
    fp = fingerprint("<build>", "build-failure", message, ["compile"], extra=run.head_sha[:10])
    body = f"""{FINGERPRINT_MARKER.format(fp=fp)}
## ملخص
194: الكود على الـ head مش بيتبني، فمفيش أي اختبار اتشغّل. ده مش Regression — دي مشكلة ترجمة
(Compile Error) لازم تتصلح قبل تقييم أي اختبار.

## التفاصيل
| البند | القيمة |
|---|---|
| الـ commit | `{run.head_sha}` |
| الـ runner | {run.runner} |
| عدد الملفات المتغيرة | {len(plan.changed)} |

## مخرجات المترجم
```text
{(output or message)[-3000:]}
```

## خطوات إعادة الإنتاج
```bash
patchimpact run --repo . --base {run.base_sha[:10]} --head {run.head_sha[:10]}
```

---
_اتولّد آلياً بواسطة PatchImpact._
"""
    return IssueDraft(
        fingerprint=fp,
        title=f"[build-failure] الكود مش بيتبني على {run.head_sha[:8]}",
        body=body,
        labels=["patchimpact", "build-failure"],
        test_id="<build>",
        classification="build-failure",
    )


def publish_drafts(
    drafts: list[IssueDraft],
    client: GitHubClient,
    store: RunStore,
    logger: Logger | None = None,
    registry: IssueRegistry | None = None,
) -> list[dict[str, Any]]:
    """Publish issue drafts with local fingerprint deduplication.

    The optional `registry` (IssueRegistry) is checked first. If a fingerprint was
    already seen in a previous run (or in the same dry-run), the existing issue
    number is reused and no new issue is created. This prevents duplicate issues
    when the pipeline is re-run (FR-31).
    """
    records: list[dict[str, Any]] = []
    for index, draft in enumerate(drafts, 1):
        store.write_issue_draft(index, draft)

        # 1️⃣ Local dedup — registry lives next to the run artefacts
        if registry is not None:
            known = registry.get(draft.fingerprint)
            if known is not None:
                records.append({
                    "number": known.get("number"),
                    "action": "deduplicated-local",
                    "test_id": draft.test_id,
                    "title": draft.title,
                    "fingerprint": draft.fingerprint,
                    "first_run": known.get("run_id"),
                })
                if logger:
                    logger.info(f"fingerprint already known (run {known.get('run_id')}) — skipped")
                continue

        # 2️⃣ GitHub-side dedup (real API call)
        existing = client.find_issue_by_fingerprint(draft.fingerprint, ["patchimpact"])
        if existing is not None:
            if registry is not None:
                registry.put(draft.fingerprint, {
                    "number": existing, "run_id": store.run_id, "source": "github",
                })
            records.append({
                "number": existing, "action": "deduplicated",
                "test_id": draft.test_id, "title": draft.title,
                "fingerprint": draft.fingerprint,
            })
            if logger:
                logger.info(f"issue #{existing} already open — skipped duplicate")
            continue

        # 3️⃣ Create new issue
        created = client.create_issue(draft.title, draft.body, draft.labels)
        record = {
            "number": created.get("number"),
            "action": "created" if not created.get("dry_run") else "dry-run",
            "test_id": draft.test_id, "title": draft.title,
            "fingerprint": draft.fingerprint,
            "path": created.get("path"),
        }
        records.append(record)
        if registry is not None:
            registry.put(draft.fingerprint, {
                "number": created.get("number"),
                "run_id": store.run_id,
                "source": "dry-run" if created.get("dry_run") else "github",
            })
    return records