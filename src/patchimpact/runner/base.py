"""Runner protocol shared by the Unity CLI runner and the dotnet shim runner."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class RunnerArtifacts:
    runner: str
    xml_path: Path
    log_path: Path | None
    duration_s: float
    exit_code: int
    test_count: int = 0


class Runner(Protocol):
    name: str

    def check_available(self) -> tuple[bool, str]:
        ...

    def run(self, tests: list[str], worktree: Path, out_dir: Path, label: str) -> RunnerArtifacts:
        ...


def find_unity_project(worktree: Path) -> Path | None:
    """Locate the Unity project root inside a worktree."""
    if (worktree / "ProjectSettings" / "ProjectVersion.txt").exists():
        return worktree
    for candidate in sorted(worktree.rglob("ProjectVersion.txt")):
        if candidate.parent.name == "ProjectSettings":
            return candidate.parent.parent
    return None
