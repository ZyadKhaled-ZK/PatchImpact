"""Run directory layout and artefact writing."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import jsonable


def slugify(text: str, limit: int = 60) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")
    return slug[:limit] or "run"


@dataclass
class RunStore:
    root: Path
    run_id: str

    @classmethod
    def create(cls, out_dir: str | Path, run_id: str) -> "RunStore":
        root = Path(out_dir) / run_id
        root.mkdir(parents=True, exist_ok=True)
        return cls(root=root, run_id=run_id)

    @staticmethod
    def new_run_id(head_sha: str) -> str:
        return f"{time.strftime('%Y%m%d-%H%M%S')}-{head_sha[:7]}"

    # -- paths ------------------------------------------------------------ #
    @property
    def plan_path(self) -> Path:
        return self.root / "plan.json"

    @property
    def run_path(self) -> Path:
        return self.root / "run.json"

    @property
    def report_path(self) -> Path:
        return self.root / "report.md"

    @property
    def graph_path(self) -> Path:
        return self.root / "graph.json"

    @property
    def issues_dir(self) -> Path:
        return self.root / "issues"

    @property
    def results_dir(self) -> Path:
        return self.root / "results"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def worktrees_dir(self) -> Path:
        return self.root / "wt"

    def worktree(self, name: str) -> Path:
        return self.worktrees_dir / name

    # -- writers ---------------------------------------------------------- #
    def write_json(self, path: Path, value: Any) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(jsonable(value), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def write_text(self, path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_plan(self, plan: Any) -> Path:
        return self.write_json(self.plan_path, plan)

    def write_run(self, run: Any) -> Path:
        return self.write_json(self.run_path, run)

    def write_issue_draft(self, index: int, draft: Any) -> Path:
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        path = self.issues_dir / f"{index:03d}-{slugify(draft.fingerprint[:12])}.json"
        return self.write_json(path, draft)

    def rel(self, path: Path) -> str:
        try:
            return os.path.relpath(path, self.root).replace("\\", "/")
        except ValueError:  # pragma: no cover - different drives
            return str(path)
