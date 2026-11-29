"""Markdown reporting (FR-34). Deterministic: same run -> same report."""

from __future__ import annotations

from ..models import Plan, RunRecord

_STATUS_AR = {
    "ok": "نجحت",
    "degraded": "نجحت (بملخص احتياطي)",
    "failed": "فشلت",
    "environment": "مشكلة بيئة",
    "build_failed": "فشل بناء",
    "planned": "خطة فقط (بدون تشغيل)",
    "running": "جارية",
}

_CLASS_AR = {
    "regression": "Regression",
    "pre-existing": "Pre-existing",
    "flaky": "Flaky",
    "fixed": "اتصلح",
    "unverified": "Unverified",
    "passed": "نجح",
    "skipped": "متخطّى",
}

_KIND_AR = {
    "script": "سكريبت",
    "prefab": "Prefab",
    "scene": "Scene",
    "asmdef": "asmdef",
    "asset": "Asset",
    "settings": "إعدادات",
    "other": "أخرى",
}


def _esc(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return "_(لا شيء)_\n"
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(_esc(c) for c in row) + " |")
    return "\n".join(out) + "\n"


def render_plan(plan: Plan, limit_impact: int = 20) -> str:
    lines: list[str] = []
    lines.append(f"# PatchImpact — خطة الاختبارات `{plan.run_id}`\n")
    lines.append(f"- **Base:** `{plan.base_sha[:10]}` ({plan.base_ref})")
    lines.append(f"- **Head:** `{plan.head_sha[:10]}` ({plan.head_ref})")
    lines.append(f"- **اختبارات المشروع:** {plan.total_tests}")
    lines.append(f"- **مختارة:** {len(plan.selection)}")
    lines.append("")

    if plan.fallback.triggered:
        lines.append(f"> **Fallback مفعّل** ({plan.fallback.rule}): {plan.fallback.reason}\n")

    lines.append("## الملفات المتغيرة\n")
    rows = []
    for change in plan.changed:
        rows.append([
            f"`{change.path}`", _KIND_AR.get(change.kind, change.kind), change.status,
            "متجاهل" if change.ignored else "نعم",
        ])
    lines.append(_table(["الملف", "النوع", "الحالة", "داخل التحليل"], rows))

    lines.append("## الأثر\n")
    rows = []
    for item in plan.impact[:limit_impact]:
        rows.append([
            f"`{item.name}`", _KIND_AR.get(item.kind, item.kind),
            f"{item.confidence:.2f}", str(item.depth), item.reasons[0] if item.reasons else "",
        ])
    lines.append(_table(["العنصر", "النوع", "الثقة", "العمق", "السبب"], rows))

    lines.append("## الاختبارات المختارة\n")
    rows = []
    for i, sel in enumerate(plan.selection, 1):
        rows.append([str(i), f"`{sel.test.id}`", f"{sel.priority:.2f}", sel.reason])
    lines.append(_table(["#", "الاختبار", "الأولوية", "السبب"], rows))

    if plan.excluded:
        lines.append(f"## اختبارات مستبعدة ({len(plan.excluded)})\n")
        rows = [[f"`{e.test_id}`", e.reason] for e in plan.excluded[:15]]
        lines.append(_table(["الاختبار", "السبب"], rows))

    if plan.gaps:
        lines.append("## Test Gaps\n")
        rows = [[f"`{g.path}`", g.reason] for g in plan.gaps]
        lines.append(_table(["الملف", "السبب"], rows))

    if plan.warnings:
        lines.append("## تحذيرات\n")
        for warning in plan.warnings:
            lines.append(f"- {warning}")
        lines.append("")
    return "\n".join(lines)


def render_report(run: RunRecord) -> str:
    plan = run.plan
    metrics = run.metrics
    lines: list[str] = []
    lines.append(f"# PatchImpact — تقرير التشغيلة `{run.run_id}`\n")
    lines.append(f"**الحالة:** {_STATUS_AR.get(run.status, run.status)}")
    lines.append(f"**Base:** `{run.base_sha[:10]}` · **Head:** `{run.head_sha[:10]}`")
    lines.append(f"**Runner:** {run.runner or '—'}")
    lines.append("")

    lines.append("## الخلاصة\n")
    lines.append(f"- اختبارات المشروع: **{metrics.total_tests}**")
    lines.append(f"- اتشغّل منها: **{metrics.selected_tests}** "
                 f"(تقليل **{metrics.reduction_pct:.1f}%**)")
    lines.append(f"- Regressions: **{metrics.regressions}** · "
                 f"Pre-existing: {metrics.pre_existing} · Flaky: {metrics.flaky} · "
                 f"Unverified: {metrics.unverified}")
    lines.append("")

    if plan is not None and plan.fallback.triggered:
        lines.append(f"> **Fallback مفعّل** ({plan.fallback.rule}): {plan.fallback.reason}\n")

    if run.errors:
        lines.append("## أخطاء\n")
        for err in run.errors:
            lines.append(f"- {err}")
        lines.append("")

    if plan is not None:
        lines.append("## الأثر\n")
        rows = []
        for item in plan.impact[:15]:
            rows.append([
                f"`{item.name}`", _KIND_AR.get(item.kind, item.kind),
                f"{item.confidence:.2f}", item.reasons[0] if item.reasons else "",
            ])
        lines.append(_table(["العنصر", "النوع", "الثقة", "السبب"], rows))

        lines.append("## خطة الاختبارات\n")
        rows = []
        for i, sel in enumerate(plan.selection, 1):
            rows.append([str(i), f"`{sel.test.id}`", f"{sel.priority:.2f}", sel.reason])
        lines.append(_table(["#", "الاختبار", "الأولوية", "السبب"], rows))

    lines.append("## النتائج\n")
    rows = []
    for result in run.results:
        note = result.reasons[0] if result.reasons else ""
        if result.classification in {"regression", "unverified"} and result.message:
            note = result.message
        rows.append([
            f"`{result.test_id}`", result.base_status, result.head_status,
            _CLASS_AR.get(result.classification, result.classification), note,
        ])
    lines.append(_table(["الاختبار", "base", "head", "التصنيف", "ملاحظة"], rows))

    if plan is not None and plan.gaps:
        lines.append("## Test Gaps\n")
        rows = [[f"`{g.path}`", g.reason] for g in plan.gaps]
        lines.append(_table(["الملف", "السبب"], rows))

    if run.issues:
        lines.append("## Issues\n")
        rows = []
        for issue in run.issues:
            rows.append([
                str(issue.get("number") or "dry-run"),
                f"`{issue.get('test_id', '')}`",
                issue.get("action", ""),
                issue.get("title", ""),
            ])
        lines.append(_table(["#", "الاختبار", "الإجراء", "العنوان"], rows))

    lines.append("## إعادة الإنتاج\n")
    lines.append("```bash")
    lines.append(f"patchimpact run --repo . --base {run.base_sha[:10]} --head {run.head_sha[:10]}")
    lines.append("```")
    return "\n".join(lines) + "\n"
