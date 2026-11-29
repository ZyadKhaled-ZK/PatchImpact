"""Git plumbing: diffs, revisions and throw-away worktrees."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .errors import GitError
from .logging import Logger


def _git(args: list[str], cwd: str | Path, check: bool = True) -> str:
    cmd = ["git", *args]
    try:
        proc = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=300,
        )
    except FileNotFoundError as exc:  # pragma: no cover - git is a hard requirement
        raise GitError("git executable not found on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(f"git timed out: {' '.join(cmd)}") from exc
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout


def is_repo(path: str | Path) -> bool:
    try:
        out = _git(["rev-parse", "--is-inside-work-tree"], path, check=False)
    except GitError:
        return False
    return out.strip() == "true"


def rev_parse(path: str | Path, ref: str) -> str:
    out = _git(["rev-parse", "--verify", f"{ref}^{{commit}}"], path).strip()
    if not out:
        raise GitError(f"cannot resolve revision {ref!r}")
    return out


def current_branch(path: str | Path) -> str:
    out = _git(["rev-parse", "--abbrev-ref", "HEAD"], path, check=False).strip()
    return out or "HEAD"


@dataclass
class DiffEntry:
    path: str
    status: str            # added | modified | deleted | renamed
    old_path: str | None = None


_STATUS_MAP = {
    "A": "added",
    "M": "modified",
    "D": "deleted",
    "R": "renamed",
    "C": "added",
    "T": "modified",
}


def diff_name_status(path: str | Path, base: str, head: str) -> list[DiffEntry]:
    """`git diff --name-status -M` between two revisions, rename aware."""
    raw = _git(["diff", "--name-status", "-M", "--no-color", base, head], path)
    entries: list[DiffEntry] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        code = parts[0][0]
        status = _STATUS_MAP.get(code)
        if status is None:
            continue
        if status == "renamed" and len(parts) >= 3:
            entries.append(DiffEntry(path=parts[2], status=status, old_path=parts[1]))
        elif len(parts) >= 2:
            entries.append(DiffEntry(path=parts[1], status=status))
    return entries


def read_file_at(path: str | Path, rev: str, rel_path: str) -> str | None:
    proc = subprocess.run(
        ["git", "show", f"{rev}:{rel_path}"], cwd=str(path),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def has_commit(path: str | Path, sha: str) -> bool:
    """True when `sha` resolves to a commit object in this repository."""
    proc = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
        cwd=str(path), capture_output=True,
    )
    return proc.returncode == 0


def fetch_sha(path: str | Path, sha: str, remote: str = "origin") -> bool:
    proc = subprocess.run(
        ["git", "fetch", "--no-tags", remote, sha],
        cwd=str(path), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc.returncode == 0


def changed_files_since(path: str | Path, rev: str, limit: int = 200) -> dict[str, int]:
    """Co-change signal: how often each file appears alongside others (FR-14, optional)."""
    raw = _git(["log", "--pretty=format:__C__", "--name-only", "-n", str(limit), rev], path, check=False)
    counts: dict[str, int] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line == "__C__":
            continue
        counts[line] = counts.get(line, 0) + 1
    return counts


# --------------------------------------------------------------------------- #
# worktrees
# --------------------------------------------------------------------------- #

def worktree_root(run_id: str) -> Path:
    """Worktrees live outside the repository to avoid nested-repo surprises."""
    root = Path(tempfile.gettempdir()) / "patchimpact" / run_id
    root.mkdir(parents=True, exist_ok=True)
    return root


def add_worktree(repo: str | Path, rev: str, dest: Path, logger: Logger | None = None) -> Path:
    dest = Path(dest)
    if dest.exists():
        remove_worktree(repo, dest, logger=logger)
    dest.parent.mkdir(parents=True, exist_ok=True)
    _git(["worktree", "add", "--detach", "--force", str(dest), rev], repo)
    if logger:
        logger.debug(f"worktree {rev[:8]} -> {dest}")
    return dest


def remove_worktree(repo: str | Path, dest: Path, logger: Logger | None = None) -> None:
    dest = Path(dest)
    _git(["worktree", "remove", "--force", str(dest)], repo, check=False)
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    _git(["worktree", "prune"], repo, check=False)
    if logger:
        logger.debug(f"removed worktree {dest}")


def prune_all(repo: str | Path) -> None:
    _git(["worktree", "prune"], repo, check=False)
