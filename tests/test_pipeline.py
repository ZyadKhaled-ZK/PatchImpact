"""End-to-end pipeline tests using a minimal git repo (no Unity needed)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.config import Config  # noqa: E402
from patchimpact.logging import Logger  # noqa: E402
from patchimpact.pipeline import RunOptions, execute  # noqa: E402


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)


def _make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@local")
    _git(repo, "config", "user.name", "Test")
    (repo / "Assets").mkdir()
    (repo / "Assets" / "Health.cs").write_text(
        "namespace Game { public class Health { public int V = 1; } }\n", encoding="utf-8"
    )
    (repo / "Assets" / "Health.cs.meta").write_text(
        "fileFormatVersion: 2\nguid: " + "a" * 32 + "\n", encoding="utf-8"
    )
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "base")
    return repo


def test_pipeline_plan_only(tmp_path: Path):
    repo = _make_repo(tmp_path)
    (repo / "Assets" / "Health.cs").write_text(
        "namespace Game { public class Health { public int V = 2; } }\n", encoding="utf-8"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "change")

    cfg = Config(repo=str(repo), base="main~1", head="main", mode="local")
    cfg.github.dry_run = True
    cfg.report.out_dir = str(tmp_path / "runs")

    outcome = execute(cfg, RunOptions(plan_only=True, use_llm=False), Logger(verbose=False))
    assert outcome.exit_code == 0
    assert outcome.run.plan is not None
    assert outcome.run.status == "planned"
    assert any(c.path == "Assets/Health.cs" for c in outcome.run.plan.changed)
    assert (outcome.store.plan_path).exists()
    assert (outcome.store.root / "plan.md").exists()


def test_pipeline_no_tests_selected_for_docs_only(tmp_path: Path):
    repo = _make_repo(tmp_path)
    (repo / "README.md").write_text("base\ndocs only\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "docs")

    cfg = Config(repo=str(repo), base="main~1", head="main", mode="local")
    cfg.github.dry_run = True
    cfg.report.out_dir = str(tmp_path / "runs")

    outcome = execute(cfg, RunOptions(plan_only=True, use_llm=False), Logger(verbose=False))
    assert outcome.run.plan is not None
    assert len(outcome.run.plan.selection) == 0
