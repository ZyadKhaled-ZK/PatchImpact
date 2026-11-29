"""Command line interface: `plan`, `run`, `report`, `graph`, `metrics` (NFR-8)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .analysis.index import build_index
from .analysis.script_graph import ScriptGraph
from .config import load_config
from .errors import ConfigError, PatchImpactError
from .logging import Logger
from .models import jsonable
from .pipeline import RunOptions, execute
from .report.render import render_plan, render_report
from .storage import RunStore

EXIT_OK = 0
EXIT_REGRESSION = 1
EXIT_ENVIRONMENT = 2
EXIT_CONFIG = 3


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", help="path to the git repository (default: config)")
    parser.add_argument("--base", help="base ref/sha (default: config)")
    parser.add_argument("--head", help="head ref/sha (default: config)")
    parser.add_argument("--config", help="path to patchimpact.yml")
    parser.add_argument("--out", help="output directory for runs (default: config)")
    parser.add_argument("--runner", choices=["auto", "unity", "shim"], help="override runner kind")
    parser.add_argument("--pr", type=int, help="GitHub PR number (requires mode=github)")
    parser.add_argument("--dry-run-issues", action="store_true", help="never touch GitHub")
    parser.add_argument("--live-issues", action="store_true", help="create real GitHub issues")
    parser.add_argument("--no-llm", action="store_true", help="skip the LLM narrator")
    parser.add_argument("--keep-worktrees", action="store_true", help="keep temp worktrees")
    parser.add_argument("--verbose", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="patchimpact",
        description="Unity-aware regression test selection agent",
    )
    parser.add_argument("--version", action="version", version=f"patchimpact {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (
        ("plan", "analyse a change and print the test plan (no Unity needed)"),
        ("run", "full pipeline: plan -> run -> classify -> report -> issue"),
    ):
        sp = sub.add_parser(name, help=help_text)
        _add_common(sp)
        if name == "plan":
            sp.add_argument("--json", action="store_true", help="print plan.json to stdout")

    rp = sub.add_parser("report", help="re-print a stored run report")
    rp.add_argument("--run", required=True, help="run id or path to a run directory")
    rp.add_argument("--out", help="runs directory (default: config)")

    gp = sub.add_parser("graph", help="dump the dependency graph as JSON")
    gp.add_argument("--repo", help="repository working tree")
    gp.add_argument("--config")
    gp.add_argument("--out", help="output file (default: graph.json)")

    mp = sub.add_parser("metrics", help="aggregate metrics across stored runs")
    mp.add_argument("--out", help="runs directory (default: config)")
    mp.add_argument("--write", action="store_true", help="write metrics.md next to the runs")

    return parser


def _config_from_args(args: argparse.Namespace):
    cfg = load_config(args.config)
    if getattr(args, "repo", None):
        cfg.repo = args.repo
    if getattr(args, "base", None):
        cfg.base = args.base
    if getattr(args, "head", None):
        cfg.head = args.head
    return cfg


def _logger(args: argparse.Namespace) -> Logger:
    return Logger(verbose=getattr(args, "verbose", False))


def cmd_plan(args: argparse.Namespace) -> int:
    cfg = _config_from_args(args)
    logger = _logger(args)
    outcome = execute(
        cfg,
        RunOptions(plan_only=True, runner_kind=args.runner, pr=args.pr,
                   out_dir=args.out, keep_worktrees=args.keep_worktrees),
        logger,
    )
    if args.json and outcome.run.plan is not None:
        print(json.dumps(jsonable(outcome.run.plan), ensure_ascii=False, indent=2))
    print(f"\nartefacts: {outcome.store.root}")
    return outcome.exit_code


def cmd_run(args: argparse.Namespace) -> int:
    cfg = _config_from_args(args)
    logger = _logger(args)
    dry_run = None
    if args.dry_run_issues:
        dry_run = True
    elif args.live_issues:
        dry_run = False
    outcome = execute(
        cfg,
        RunOptions(
            plan_only=False, dry_run_issues=dry_run, use_llm=not args.no_llm,
            runner_kind=args.runner, pr=args.pr, out_dir=args.out,
            keep_worktrees=args.keep_worktrees,
            live_optin=bool(args.live_issues),
        ),
        logger,
    )
    run = outcome.run
    print()
    print(f"run:     {run.run_id}")
    print(f"status:  {run.status}")
    print(f"tests:   {run.metrics.selected_tests}/{run.metrics.total_tests} "
          f"(reduction {run.metrics.reduction_pct:.1f}%)")
    print(f"issues:  {len(run.issues)}")
    print(f"report:  {outcome.store.report_path}")
    return outcome.exit_code


def cmd_report(args: argparse.Namespace) -> int:
    cfg = load_config(args.out and None)
    runs_dir = Path(args.out or cfg.report.out_dir)
    candidate = Path(args.run)
    if candidate.exists():
        run_dir = candidate
    else:
        run_dir = runs_dir / args.run
    if not run_dir.exists():
        print(f"run not found: {run_dir}", file=sys.stderr)
        return EXIT_CONFIG
    report = run_dir / "report.md"
    plan = run_dir / "plan.md"
    if report.exists():
        print(report.read_text(encoding="utf-8"))
    elif plan.exists():
        print(plan.read_text(encoding="utf-8"))
    else:
        print(f"no report in {run_dir}", file=sys.stderr)
        return EXIT_CONFIG
    return EXIT_OK


def cmd_graph(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    repo = Path(args.repo or cfg.repo).resolve()
    logger = _logger(args)
    index = build_index(repo, logger)
    graph = ScriptGraph(index)
    out = Path(args.out) if args.out else Path("graph.json")
    out.write_text(json.dumps(graph.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"nodes={len(graph.nodes)} edges={len(graph.edges)} -> {out}")
    return EXIT_OK


def cmd_metrics(args: argparse.Namespace) -> int:
    cfg = load_config(None)
    runs_dir = Path(args.out or cfg.report.out_dir)
    if not runs_dir.exists():
        print(f"no runs directory: {runs_dir}", file=sys.stderr)
        return EXIT_CONFIG
    rows = []
    for run_file in sorted(runs_dir.glob("*/run.json")):
        try:
            data = json.loads(run_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        metrics = data.get("metrics") or {}
        rows.append({
            "run": data.get("run_id", run_file.parent.name),
            "status": data.get("status", ""),
            "selected": metrics.get("selected_tests", 0),
            "total": metrics.get("total_tests", 0),
            "reduction": metrics.get("reduction_pct", 0.0),
            "regressions": metrics.get("regressions", 0),
            "flaky": metrics.get("flaky", 0),
            "duration": metrics.get("duration_s", 0.0),
        })
    if not rows:
        print("no runs found")
        return EXIT_OK
    print(f"{'run':<24} {'status':<12} {'sel/total':>10} {'red%':>7} {'reg':>4} {'flaky':>6}")
    for row in rows:
        print(f"{row['run']:<24} {row['status']:<12} "
              f"{row['selected']}/{row['total']:<7} {row['reduction']:>7.1f} "
              f"{row['regressions']:>4} {row['flaky']:>6}")
    if args.write:
        lines = ["# PatchImpact — metrics\n",
                 "| run | status | selected/total | reduction % | regressions | flaky |",
                 "|---|---|---|---|---|---|"]
        for row in rows:
            lines.append(
                f"| `{row['run']}` | {row['status']} | {row['selected']}/{row['total']} | "
                f"{row['reduction']:.1f} | {row['regressions']} | {row['flaky']} |"
            )
        (runs_dir / "metrics.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nwrote {runs_dir / 'metrics.md'}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "plan": cmd_plan, "run": cmd_run, "report": cmd_report,
        "graph": cmd_graph, "metrics": cmd_metrics,
    }
    try:
        return handlers[args.command](args)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except PatchImpactError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ENVIRONMENT
    except KeyboardInterrupt:  # pragma: no cover
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
