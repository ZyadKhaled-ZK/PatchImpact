"""End-to-end orchestration: diff -> impact -> selection -> run -> classify -> report -> issue."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from .analysis.impact import analyze_impact
from .analysis.index import ProjectIndex, build_index
from .analysis.script_graph import ScriptGraph
from .config import Config
from .errors import (
    BuildFailure, ConfigError, EnvironmentFailure, GitHubError, PatchImpactError, RunnerError,
)
from .gitops import (
    add_worktree, diff_name_status, fetch_sha, has_commit, is_repo, remove_worktree,
    rev_parse, worktree_root,
)
from .github.client import GitHubClient
from .logging import Logger
from .models import (
    ChangedFile, Plan, RunMetrics, RunRecord, TestCase, classify_path, now_iso,
)
from .report.issue import IssueRegistry, build_drafts, build_failure_draft, publish_drafts
from .report.llm import LLMReporter
from .report.render import render_plan, render_report
from .results.classify import classify_with_reruns
from .runner.baseline import make_runner, run_and_parse
from .selection.discover import discover_tests
from .selection.link import link_tests
from .selection.selector import select_tests
from .storage import RunStore


@dataclass
class RunOptions:
    plan_only: bool = False
    dry_run_issues: bool | None = None
    use_llm: bool = True
    runner_kind: str | None = None
    pr: int | None = None
    keep_worktrees: bool = False
    out_dir: str | None = None


@dataclass
class RunOutcome:
    run: RunRecord
    store: RunStore
    exit_code: int = 0
    notes: list[str] = field(default_factory=list)


def _to_changed(entry, index: ProjectIndex | None, cfg: Config) -> ChangedFile:
    kind = classify_path(entry.path)
    asset_path = entry.path[: -len(".meta")] if entry.path.endswith(".meta") else entry.path
    is_test = False
    if kind == "script" and index is not None:
        is_test = index.is_test_script(asset_path)
    elif kind == "script":
        is_test = "/tests/" in f"/{asset_path.lower()}/"
    ignored = cfg.analysis.is_ignored(entry.path) or kind == "other"
    reason = None
    if cfg.analysis.is_ignored(entry.path):
        reason = "مطابق لقاعدة ignore"
    elif kind == "other":
        reason = "نوع ملف غير مؤثر"
    return ChangedFile(
        path=entry.path, status=entry.status, kind=kind,
        old_path=entry.old_path, is_test=is_test, ignored=ignored, ignore_reason=reason,
    )


def _has_commit(repo: Path, sha: str) -> bool:
    return has_commit(repo, sha)


def _resolve_revs(repo: Path, cfg: Config, opts: RunOptions, client: GitHubClient | None, logger: Logger):
    if opts.pr is not None:
        if client is None or not cfg.github.repo:
            raise ConfigError("--pr يحتاج mode=github و github.repo")
        try:
            data = client.pull_request(opts.pr)
        except GitHubError as exc:
            raise ConfigError(f"مش قادر أجيب الـ PR #{opts.pr}: {exc}") from exc
        base_sha = data["base"]["sha"]
        head_sha = data["head"]["sha"]
        for sha in (base_sha, head_sha):
            if not _has_commit(repo, sha):
                fetch_sha(repo, sha)
        if not _has_commit(repo, base_sha) or not _has_commit(repo, head_sha):
            raise ConfigError("الـ commits بتاعة الـ PR مش موجودة محلياً — اعمل git fetch الأول")
        return base_sha, head_sha, f"PR#{opts.pr} base", f"PR#{opts.pr} head"
    return (
        rev_parse(repo, cfg.base), rev_parse(repo, cfg.head),
        cfg.base, cfg.head,
    )


def execute(cfg: Config, opts: RunOptions, logger: Logger) -> RunOutcome:
    started = time.time()
    repo = cfg.repo_path
    if not is_repo(repo):
        raise ConfigError(f"`{repo}` مش git repository")

    dry_run = cfg.github.dry_run if opts.dry_run_issues is None else opts.dry_run_issues
    client = GitHubClient(
        repo=cfg.github.repo,
        token=cfg.github.token,
        api_url=cfg.github.api_url,
        dry_run=dry_run,
        out_dir=None,
        logger=logger,
    )

    base_sha, head_sha, base_ref, head_ref = _resolve_revs(repo, cfg, opts, client, logger)
    run_id = RunStore.new_run_id(head_sha)
    store = RunStore.create(opts.out_dir or cfg.report.out_dir, run_id)
    client.out_dir = store.issues_dir
    logger.jsonl_path = str(store.logs_dir / "run.jsonl")

    run = RunRecord(
        run_id=run_id, repo=cfg.github.repo or str(repo),
        base_sha=base_sha, head_sha=head_sha, runner="",
    )
    # Registry lives one level above the run folder so fingerprints survive
    # across runs (FR-31). In dry-run mode this also makes dedup observable.
    registry = IssueRegistry(Path(store.root).parent / "issue-registry.json")
    logger.step(f"run {run_id}: {base_sha[:8]} -> {head_sha[:8]}")

    wt_root = worktree_root(run_id)
    base_wt = add_worktree(repo, base_sha, wt_root / "base", logger)
    head_wt = add_worktree(repo, head_sha, wt_root / "head", logger)

    try:
        return _execute_in_worktrees(
            cfg, opts, logger, run, store, repo, base_wt, head_wt,
            client, dry_run, started, registry,
        )
    finally:
        if not opts.keep_worktrees:
            remove_worktree(repo, base_wt, logger)
            remove_worktree(repo, head_wt, logger)


def _execute_in_worktrees(
    cfg: Config, opts: RunOptions, logger: Logger, run: RunRecord, store: RunStore,
    repo: Path, base_wt: Path, head_wt: Path, client: GitHubClient,
    dry_run: bool, started: float, registry: IssueRegistry | None = None,
) -> RunOutcome:
    # ---- analysis ---------------------------------------------------- #
    logger.step("indexing head worktree")
    index = build_index(head_wt, logger)
    tests = link_tests(index, discover_tests(index), cfg)
    graph = ScriptGraph(index)
    store.write_json(store.graph_path, graph.to_dict())

    logger.step("reading diff")
    entries = diff_name_status(repo, run.base_sha, run.head_sha)
    changed = [_to_changed(entry, index, cfg) for entry in entries]
    relevant = [c for c in changed if not c.ignored]
    logger.info(f"{len(changed)} ملف متغير، {len(relevant)} داخل التحليل")

    impact = analyze_impact(changed, index, graph, cfg)
    selection = select_tests(index, tests, impact, changed, cfg)

    plan = Plan(
        run_id=run.run_id, repo=run.repo,
        base_sha=run.base_sha, head_sha=run.head_sha,
        base_ref=cfg.base if opts.pr is None else f"PR#{opts.pr}",
        head_ref=cfg.head if opts.pr is None else f"PR#{opts.pr}",
        changed=changed, impact=impact.items,
        selection=selection.selected, excluded=selection.excluded,
        gaps=selection.gaps, fallback=selection.fallback,
        warnings=list(index.warnings) + list(impact.warnings) + list(selection.warnings),
        total_tests=len(tests),
    )
    run.plan = plan
    store.write_plan(plan)
    store.write_text(store.root / "plan.md", render_plan(plan))
    logger.info(
        f"impact: {len(plan.impact)} عنصر · selected: {len(plan.selection)}/{plan.total_tests}"
        + (" · FALLBACK" if plan.fallback.triggered else "")
    )

    if opts.plan_only:
        run.status = "planned"
        run.finished_at = now_iso()
        store.write_text(store.report_path, render_report(run))
        store.write_run(run)
        print(render_plan(plan))
        return RunOutcome(run=run, store=store, exit_code=0, notes=["plan-only"])

    # ---- execution --------------------------------------------------- #
    selected = [s.test for s in plan.selection]
    if not selected:
        logger.warn("مفيش اختبارات مختارة — مش هيتم تشغيل أي حاجة")
        run.status = "ok"
        run.finished_at = now_iso()
        _finish(run, store, plan, selected, started)
        return RunOutcome(run=run, store=store, exit_code=0, notes=["no-tests-selected"])

    runner = make_runner(cfg, repo, logger, opts.runner_kind)
    available, detail = runner.check_available()
    run.runner = runner.name
    if not available:
        logger.error(f"runner غير متاح: {detail}")
        run.status = "environment"
        run.errors.append(f"runner `{runner.name}` غير متاح: {detail}")
        run.finished_at = now_iso()
        store.write_text(store.report_path, render_report(run))
        store.write_run(run)
        return RunOutcome(run=run, store=store, exit_code=2, notes=["environment"])

    logger.step(f"running {len(selected)} tests on head ({runner.name})")
    try:
        _, head_outcomes = run_and_parse(runner, [t.id for t in selected], head_wt, store.results_dir, "head")
        logger.step("running baseline on base")
        _, base_outcomes = run_and_parse(runner, [t.id for t in selected], base_wt, store.results_dir, "base")
    except BuildFailure as exc:
        logger.error(str(exc))
        run.status = "build_failed"
        run.errors.append(str(exc))
        run.finished_at = now_iso()
        draft = build_failure_draft(run, plan, str(exc), str(exc.details.get("output", "")))
        run.issues = publish_drafts([draft], client, store, logger, registry)
        store.write_text(store.report_path, render_report(run))
        store.write_run(run)
        return RunOutcome(run=run, store=store, exit_code=2, notes=["build-failed"])
    except EnvironmentFailure as exc:
        logger.error(str(exc))
        run.status = "environment"
        run.errors.append(str(exc))
        run.finished_at = now_iso()
        store.write_text(store.report_path, render_report(run))
        store.write_run(run)
        return RunOutcome(run=run, store=store, exit_code=2, notes=["environment"])
    except RunnerError as exc:
        logger.error(str(exc))
        run.status = "failed"
        run.errors.append(str(exc))
        run.finished_at = now_iso()
        store.write_text(store.report_path, render_report(run))
        store.write_run(run)
        return RunOutcome(run=run, store=store, exit_code=2, notes=["runner-error"])

    # ---- classification ---------------------------------------------- #
    def rerun_batch(ids: list[str], attempt: int):
        logger.step(f"re-running {len(ids)} failing tests (attempt {attempt})")
        _, outcomes = run_and_parse(runner, ids, head_wt, store.results_dir, f"rerun-{attempt}")
        return outcomes

    run.results = classify_with_reruns(
        selected, base_outcomes, head_outcomes, impact.by_node(),
        rerun_batch if cfg.runner.reruns > 0 else None,
        cfg.runner.reruns,
    )

    # ---- reporting ---------------------------------------------------- #
    degraded = False
    drafts = []
    failures = [r for r in run.results if r.classification in {"regression", "unverified"}]
    if failures:
        llm = LLMReporter(cfg.llm, logger) if (opts.use_llm and cfg.llm.enabled) else None
        if llm is not None and not llm.available:
            logger.warn("LLM مش متاح (مفتاح ناقص) — هستخدم template + label needs-summary")
            degraded = True
        drafts, llm_degraded = build_drafts(run, plan, llm, logger)
        degraded = degraded or llm_degraded
        run.issues = publish_drafts(drafts, client, store, logger, registry)
        if opts.pr is not None and client.live:
            try:
                client.comment_on_pr(opts.pr, render_report(run))
            except GitHubError as exc:
                logger.warn(f"PR comment failed: {exc}")

    _finish(run, store, plan, selected, started)
    run.status = "degraded" if (degraded and failures) else "ok"
    store.write_text(store.report_path, render_report(run))
    store.write_run(run)

    regressions = sum(1 for r in run.results if r.classification == "regression")
    exit_code = 1 if regressions else 0
    logger.info(
        f"done in {run.metrics.duration_s:.1f}s · regressions={regressions} "
        f"reduction={run.metrics.reduction_pct:.1f}%"
    )
    return RunOutcome(run=run, store=store, exit_code=exit_code)


def _finish(run: RunRecord, store: RunStore, plan: Plan, selected: list[TestCase], started: float) -> None:
    run.finished_at = now_iso()
    metrics = RunMetrics(
        total_tests=plan.total_tests,
        selected_tests=len(selected),
        reduction_pct=(
            round((1 - len(selected) / plan.total_tests) * 100, 1)
            if plan.total_tests else 0.0
        ),
    )
    for result in run.results:
        if result.classification == "regression":
            metrics.regressions += 1
        elif result.classification == "pre-existing":
            metrics.pre_existing += 1
        elif result.classification == "flaky":
            metrics.flaky += 1
        elif result.classification == "unverified":
            metrics.unverified += 1
    metrics.duration_s = round(time.time() - started, 2)
    run.metrics = metrics
    store.write_run(run)
