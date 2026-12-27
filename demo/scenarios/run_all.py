#!/usr/bin/env python3
"""Run the six demo scenarios end to end and assert the expected behaviour.

Usage:
    python demo/scenarios/run_all.py            # all scenarios
    python demo/scenarios/run_all.py S1 S5      # a subset
    python demo/scenarios/run_all.py --keep     # keep the demo repo between runs

Each scenario creates a branch off `main` in a throw-away repo, runs the full
PatchImpact pipeline with the dotnet shim runner, and checks the outcome. The
aggregated numbers are written to `demo/REPORT.md`.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.config import Config                      # noqa: E402
from patchimpact.logging import Logger                     # noqa: E402
from patchimpact.pipeline import RunOptions, execute       # noqa: E402
from patchimpact.storage import RunStore                   # noqa: E402

DEMO_SRC = ROOT / "demo" / "unity-project"
REPO = ROOT / "demo-repo"
OUT_DIR = ROOT / "runs-demo"
REPORT = ROOT / "demo" / "REPORT.md"

sys.path.insert(0, str(ROOT / "demo"))
import gen_meta  # noqa: E402


# --------------------------------------------------------------------------- #
# scenario definitions
# --------------------------------------------------------------------------- #

@dataclass
class Scenario:
    id: str
    title: str
    edits: list[tuple] = field(default_factory=list)
    expect: dict = field(default_factory=dict)


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def _write(rel: str, content: str) -> None:
    path = REPO / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


S3_HEALTH = """using System;

namespace PatchImpact.Core
{
    /// <summary>Pure C# health model (refactor: extracted clamp helper, renamed field).</summary>
    public class Health
    {
        private int value;

        public Health(int max)
        {
            if (max <= 0) throw new ArgumentOutOfRangeException(nameof(max));
            Max = max;
            value = max;
        }

        public int Max { get; private set; }
        public int Current { get { return value; } }
        public bool IsDead { get { return value <= 0; } }

        public int Damage(int amount)
        {
            if (amount < 0) throw new ArgumentOutOfRangeException(nameof(amount));
            int before = value;
            value = Clamp(value - amount, 0, Max);
            return before - value;
        }

        public int Heal(int amount)
        {
            if (amount < 0) throw new ArgumentOutOfRangeException(nameof(amount));
            int before = value;
            value = Clamp(value + amount, 0, Max);
            return value - before;
        }

        private static int Clamp(int value, int min, int max)
        {
            if (value < min) return min;
            if (value > max) return max;
            return value;
        }
    }
}
"""

S6_COMBO = """using System;

namespace PatchImpact.Gameplay
{
    /// <summary>New scoring streak system — intentionally shipped without tests.</summary>
    public class ComboSystem
    {
        private int streak;

        public int Streak { get { return streak; } }

        public int Register()
        {
            streak += 1;
            return streak;
        }

        public void Break()
        {
            streak = 0;
        }
    }
}
"""

SCENARIOS: list[Scenario] = [
    Scenario(
        id="S1",
        title="تغيير معادلة الضرر (Regression حقيقي)",
        edits=[(
            "replace",
            "Assets/Scripts/Core/DamageCalculator.cs",
            "float reduction = armor / (armor + 100f);",
            "float reduction = armor / (armor + 80f);",
        )],
        expect={
            "regressions": [
                "PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor_HalvesDamage",
                "PatchImpact.Tests.CombatResolverTests.ApplyDamage_WithArmor_UsesCalculator",
            ],
            "max_selected": 12,
            "min_issues": 2,
        },
    ),
    Scenario(
        id="S2",
        title="تغيير اسم حقل متسلسل في Prefab (كشف عبر GUID)",
        edits=[(
            "replace",
            "Assets/Prefabs/Player.prefab",
            "  maxHealth: 100",
            "  maximumHealth: 100",
        )],
        expect={
            "regressions": [],
            "impact_paths": ["Assets/Prefabs/Player.prefab", "Assets/Scripts/Unity/PlayerHealthBehaviour.cs"],
            "serialization_field": "maximumHealth",
            "max_selected": 12,
        },
    ),
    Scenario(
        id="S3",
        title="Refactor بدون تغيير سلوك",
        edits=[("write", "Assets/Scripts/Core/Health.cs", S3_HEALTH)],
        expect={"regressions": [], "max_selected": 8},
    ),
    Scenario(
        id="S4",
        title="تغيير غير مؤثر (README)",
        edits=[("append", "README.md", "\n\nملاحظة توثيقية بس — مفيش كود اتغير.\n")],
        expect={"regressions": [], "exact_selected": 0, "max_issues": 0},
    ),
    Scenario(
        id="S5",
        title="تغيير في asmdef (Fallback لكل الاختبارات)",
        edits=[(
            "replace",
            "Assets/Scripts/Gameplay/PatchImpact.Gameplay.asmdef",
            '"versionDefines": [],',
            '"versionDefines": [\n        {\n            "name": "com.unity.test-framework",\n'
            '            "expression": "1.1.33",\n            "define": "PATCHIMPACT_TESTS"\n        }\n    ],',
        )],
        expect={"regressions": [], "fallback": True},
    ),
    Scenario(
        id="S6",
        title="كود جديد بدون اختبارات (Test Gap)",
        edits=[("write", "Assets/Scripts/Gameplay/ComboSystem.cs", S6_COMBO)],
        expect={"regressions": [], "gap_path": "Assets/Scripts/Gameplay/ComboSystem.cs"},
    ),
]


# --------------------------------------------------------------------------- #
# repo + git helpers
# --------------------------------------------------------------------------- #

def rmtree_force(path: Path) -> None:
    """Windows: git objects are read-only, so plain rmtree fails with WinError 5."""
    def _on_error(func, target, _exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass

    if path.exists():
        shutil.rmtree(path, onexc=_on_error)


# Fixed commit dates make every scenario branch reproducible: the same head SHA
# comes out on any machine and on every re-run, which is what lets
# demo/site/build_data.py map runs-demo/ folders to S1..S6 by commit.
COMMIT_EPOCH = "2026-01-01T00:00:00+00:00"


def git(*args: str, cwd: Path = REPO, date: str | None = None) -> str:
    env = None
    if date is not None:
        env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    proc = subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def setup_repo(keep: bool) -> None:
    if REPO.exists():
        if keep:
            return
        rmtree_force(REPO)
    shutil.copytree(DEMO_SRC, REPO)
    (REPO / "README.md").write_text(
        "# PatchImpact demo repo\n\nMini Unity project used by the scenario runner.\n",
        encoding="utf-8",
    )
    gen_meta.ensure_metas(REPO)
    gen_meta.resolve_tokens(REPO)
    git("init", "-b", "main", cwd=REPO)
    git("config", "user.email", "demo@patchimpact.local")
    git("config", "user.name", "PatchImpact Demo")
    git("config", "commit.gpgsign", "false")
    git("add", "-A")
    git("commit", "-m", "base: demo project", date=COMMIT_EPOCH)
    git("branch", "-M", "main")


def apply_edits(scenario: Scenario) -> None:
    for edit in scenario.edits:
        kind = edit[0]
        if kind == "replace":
            _, rel, old, new = edit
            text = _read(rel)
            if old not in text:
                raise AssertionError(f"{scenario.id}: pattern not found in {rel}: {old!r}")
            _write(rel, text.replace(old, new, 1))
        elif kind == "write":
            _, rel, content = edit
            _write(rel, content)
        elif kind == "append":
            _, rel, content = edit
            path = REPO / rel
            path.write_text(path.read_text(encoding="utf-8") + content, encoding="utf-8")
        else:
            raise AssertionError(f"unknown edit kind {kind}")
    gen_meta.ensure_metas(REPO)
    gen_meta.resolve_tokens(REPO)


def scenario_config(head: str) -> Config:
    cfg = Config(repo=str(REPO), base="main", head=head, mode="local")
    cfg.runner.kind = "shim"
    cfg.runner.reruns = 2
    cfg.github.dry_run = True
    cfg.report.out_dir = str(OUT_DIR)
    return cfg


# --------------------------------------------------------------------------- #
# assertions
# --------------------------------------------------------------------------- #

def check_scenario(scenario: Scenario, outcome) -> list[tuple[bool, str]]:
    run = outcome.run
    plan = run.plan
    checks: list[tuple[bool, str]] = []
    expect = scenario.expect

    regressions = sorted(r.test_id for r in run.results if r.classification == "regression")
    expected_regressions = sorted(expect.get("regressions", []))
    checks.append((
        regressions == expected_regressions,
        f"regressions == {expected_regressions or '[]'} (وجدنا: {regressions or '[]'})",
    ))

    if "exact_selected" in expect:
        checks.append((
            len(plan.selection) == expect["exact_selected"],
            f"selected == {expect['exact_selected']} (وجدنا {len(plan.selection)})",
        ))
    if "max_selected" in expect:
        checks.append((
            len(plan.selection) <= expect["max_selected"],
            f"selected <= {expect['max_selected']} (وجدنا {len(plan.selection)})",
        ))
    if "min_issues" in expect:
        checks.append((
            len(run.issues) >= expect["min_issues"],
            f"issues >= {expect['min_issues']} (وجدنا {len(run.issues)})",
        ))
    if "max_issues" in expect:
        checks.append((
            len(run.issues) <= expect["max_issues"],
            f"issues <= {expect['max_issues']} (وجدنا {len(run.issues)})",
        ))
    if expect.get("fallback"):
        checks.append((
            plan.fallback.triggered,
            "fallback triggered",
        ))
    for path in expect.get("impact_paths", []):
        checks.append((
            any(item.path == path for item in plan.impact),
            f"impact includes {path}",
        ))
    if "serialization_field" in expect:
        field_name = expect["serialization_field"]
        checks.append((
            any(issue.field_name == field_name for issue in plan_issues(outcome)),
            f"serialization issue on `{field_name}`",
        ))
    if "gap_path" in expect:
        gap_path = expect["gap_path"]
        checks.append((
            any(gap.path == gap_path for gap in plan.gaps),
            f"test gap on {gap_path}",
        ))
    return checks


def plan_issues(outcome):
    """Serialization issues are surfaced through the plan's impact reasons."""
    from patchimpact.analysis.impact import analyze_impact  # noqa: F401 (documented below)
    # The pipeline stores them on the impact analysis; re-derive from reasons text.
    class _Issue:
        def __init__(self, field_name: str) -> None:
            self.field_name = field_name

    found = []
    for item in outcome.run.plan.impact:
        for reason in item.reasons:
            marker = "الحقل `"
            if marker in reason:
                field_name = reason.split(marker, 1)[1].split("`", 1)[0]
                found.append(_Issue(field_name))
    return found


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenarios", nargs="*", help="scenario ids (default: all)")
    parser.add_argument("--keep", action="store_true", help="keep demo-repo between runs")
    args = parser.parse_args(argv)

    selected = [s for s in SCENARIOS if not args.scenarios or s.id in args.scenarios]
    if not selected:
        print(f"unknown scenario(s): {args.scenarios}")
        return 2

    setup_repo(args.keep)
    if not args.keep and OUT_DIR.exists():
        rmtree_force(OUT_DIR)

    rows = []
    failures = 0
    logger = Logger(verbose=False)

    for scenario in selected:
        branch = f"scenario/{scenario.id}"
        git("checkout", "-B", branch, "main")
        apply_edits(scenario)
        git("add", "-A")
        # The minute encodes the scenario's position in SCENARIOS (S1 -> :01),
        # so running a subset still produces the same head SHA per scenario.
        commit_date = f"2026-01-01T00:{SCENARIOS.index(scenario) + 1:02d}:00+00:00"
        git("commit", "-m", f"{scenario.id}: {scenario.title}", date=commit_date)
        git("checkout", "main")

        print(f"\n=== {scenario.id} — {scenario.title} ===")
        cfg = scenario_config(branch)
        try:
            outcome = execute(
                cfg,
                RunOptions(plan_only=False, dry_run_issues=True, use_llm=True,
                           runner_kind="shim", keep_worktrees=False),
                logger,
            )
        except Exception as exc:  # surface the failure but keep going
            print(f"  !! pipeline error: {exc}")
            rows.append({
                "id": scenario.id, "title": scenario.title, "status": "ERROR",
                "selected": 0, "total": 0, "reduction": 0.0,
                "regressions": 0, "issues": 0, "checks": [(False, str(exc))],
            })
            failures += 1
            continue

        checks = check_scenario(scenario, outcome)
        ok = all(passed for passed, _ in checks)
        failures += 0 if ok else 1
        for passed, text in checks:
            print(f"  {'PASS' if passed else 'FAIL'}  {text}")
        metrics = outcome.run.metrics
        rows.append({
            "id": scenario.id, "title": scenario.title,
            "status": "PASS" if ok else "FAIL",
            "selected": metrics.selected_tests, "total": metrics.total_tests,
            "reduction": metrics.reduction_pct,
            "regressions": metrics.regressions,
            "issues": len(outcome.run.issues),
            "checks": checks,
            "run": outcome.run.run_id,
        })

    write_report(rows)
    print(f"\n{'ALL PASSED' if failures == 0 else f'{failures} scenario(s) failed'}")
    print(f"report: {REPORT}")
    return 0 if failures == 0 else 1


def write_report(rows: list[dict]) -> None:
    lines = ["# PatchImpact — نتائج سيناريوهات الـ Demo\n"]
    lines.append("اتولّد آلياً بواسطة `demo/scenarios/run_all.py`.\n")
    lines.append("| السيناريو | الوصف | النتيجة | مختار/الكل | تقليل | Regressions | Issues |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in rows:
        reduction = f"{row['reduction']:.0f}%"
        lines.append(
            f"| {row['id']} | {row['title']} | **{row['status']}** | "
            f"{row['selected']}/{row['total']} | {reduction} | "
            f"{row['regressions']} | {row['issues']} |"
        )

    executed = [r for r in rows if r["total"]]
    if executed:
        avg_reduction = sum(r["reduction"] for r in executed) / len(executed)
        lines.append(f"\n**متوسط التقليل:** {avg_reduction:.1f}% "
                     f"(الهدف من الـ SRS: ≥ 50%)")

    lines.append("\n## تفاصيل الفحوصات\n")
    for row in rows:
        lines.append(f"### {row['id']} — {row['title']}\n")
        for passed, text in row["checks"]:
            lines.append(f"- {'✅' if passed else '❌'} {text}")
        lines.append("")

    lines.append("## إعادة التشغيل\n")
    lines.append("```bash")
    lines.append("python demo/scenarios/run_all.py")
    lines.append("patchimpact metrics --out runs-demo")
    lines.append("```")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
