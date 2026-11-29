"""Real Unity runner (`-batchmode -runTests`), used by GameCI / local editors."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from ..config import RunnerConfig
from ..errors import EnvironmentFailure, RunnerError
from ..logging import Logger
from .base import RunnerArtifacts, find_unity_project


class UnityCliRunner:
    name = "unity"

    def __init__(self, cfg: RunnerConfig, repo_root: Path, logger: Logger | None = None) -> None:
        self.cfg = cfg
        self.repo_root = Path(repo_root)
        self.logger = logger

    def check_available(self) -> tuple[bool, str]:
        path = Path(self.cfg.unity_path) if self.cfg.unity_path else None
        if path is None or not path.exists():
            return False, "مسار Unity Editor غير مضبوط أو غير موجود (runner.unity_path)"
        return True, str(path)

    def build_command(self, project: Path, filter_value: str, xml_path: Path, log_path: Path) -> list[str]:
        cmd = [
            self.cfg.unity_path,
            "-batchmode",
            "-nographics",
            "-projectPath", str(project),
            "-runTests",
            "-testPlatform", self.cfg.platform,
            "-testResults", str(xml_path),
            "-logFile", str(log_path),
        ]
        if filter_value:
            cmd += ["-testFilter", filter_value]
        return cmd

    def run(self, tests: list[str], worktree: Path, out_dir: Path, label: str) -> RunnerArtifacts:
        ok, detail = self.check_available()
        if not ok:
            raise EnvironmentFailure(detail)

        project = find_unity_project(Path(worktree))
        if project is None:
            raise EnvironmentFailure(f"مفيش مشروع Unity في {worktree}")

        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        xml_path = out_dir / f"{label}.xml"
        log_path = out_dir / f"{label}.log"
        if xml_path.exists():
            xml_path.unlink()

        # Unity's -testFilter takes a semicolon separated list of full names.
        filter_value = ";".join(tests)
        cmd = self.build_command(project, filter_value, xml_path, log_path)
        if self.logger:
            self.logger.debug(f"unity: {len(tests)} tests, filter len={len(filter_value)}")

        started = time.time()
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=self.cfg.timeout_s,
            )
        except FileNotFoundError as exc:
            raise EnvironmentFailure(f"Unity executable not found: {cmd[0]}") from exc
        except subprocess.TimeoutExpired as exc:
            raise RunnerError(f"تشغيل Unity تجاوز الـ timeout ({self.cfg.timeout_s}s)") from exc

        if not xml_path.exists():
            tail = ""
            if log_path.exists():
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            raise EnvironmentFailure(
                "Unity خلص من غير ملف نتائج — غالباً ترخيص أو مشكلة بيئة",
                exit_code=proc.returncode, log_tail=tail,
            )
        return RunnerArtifacts(
            runner=self.name, xml_path=xml_path, log_path=log_path,
            duration_s=round(time.time() - started, 2), exit_code=proc.returncode,
            test_count=len(tests),
        )
