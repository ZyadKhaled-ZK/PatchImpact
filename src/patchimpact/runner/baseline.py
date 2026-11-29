"""Runner selection + baseline execution helpers."""

from __future__ import annotations

from pathlib import Path

from ..config import Config
from ..logging import Logger
from ..models import TestOutcome
from ..results.nunit import parse_nunit
from .base import Runner, RunnerArtifacts
from .dotnet_shim import DotnetShimRunner
from .unity_cli import UnityCliRunner


def make_runner(cfg: Config, repo_root: Path, logger: Logger | None = None, kind: str | None = None) -> Runner:
    choice = (kind or cfg.runner.kind).lower()
    if choice == "auto":
        unity = UnityCliRunner(cfg.runner, repo_root, logger)
        available, _ = unity.check_available()
        choice = "unity" if available else "shim"
    if choice == "unity":
        return UnityCliRunner(cfg.runner, repo_root, logger)
    if choice == "shim":
        return DotnetShimRunner(cfg.runner, repo_root, logger)
    raise ValueError(f"unknown runner kind: {choice}")


def run_and_parse(
    runner: Runner,
    tests: list[str],
    worktree: Path,
    out_dir: Path,
    label: str,
) -> tuple[RunnerArtifacts, dict[str, TestOutcome]]:
    artifacts = runner.run(tests, worktree, out_dir, label)
    outcomes = parse_nunit(artifacts.xml_path)
    return artifacts, outcomes
