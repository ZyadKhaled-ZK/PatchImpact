"""Configuration loading and validation (`patchimpact.yml`)."""

from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .errors import ConfigError


@dataclass
class GitHubConfig:
    repo: str = ""
    token_env: str = "GITHUB_TOKEN"
    api_url: str = "https://api.github.com"
    labels: list[str] = field(default_factory=lambda: ["patchimpact"])
    dry_run: bool = True
    # Real issues require an explicit opt-in even when dry_run is false.
    allow_live_issues: bool = False
    max_issues_per_run: int = 10

    @property
    def token(self) -> str | None:
        return os.environ.get(self.token_env) or None


@dataclass
class AnalysisConfig:
    max_depth: int = 3
    confidence_threshold: float = 0.5
    ignore: list[str] = field(default_factory=list)
    global_paths: list[str] = field(default_factory=list)

    def is_ignored(self, path: str) -> bool:
        posix = path.replace("\\", "/")
        return any(fnmatch.fnmatch(posix, pat) for pat in self.ignore)

    def is_global(self, path: str) -> bool:
        posix = path.replace("\\", "/")
        return any(fnmatch.fnmatch(posix, pat) for pat in self.global_paths)


@dataclass
class SelectionConfig:
    naming_convention: bool = True
    coverage_map: str | None = None


@dataclass
class ShimConfig:
    harness_dir: str = "demo/harness"
    source_globs: list[str] = field(default_factory=lambda: [
        "Assets/Scripts/Core/**/*.cs",
        "Assets/Scripts/Gameplay/**/*.cs",
        "Assets/Tests/EditMode/**/*.cs",
    ])
    dotnet: str = "dotnet"
    target_framework: str = "auto"


@dataclass
class RunnerConfig:
    kind: str = "auto"
    unity_path: str = ""
    platform: str = "EditMode"
    timeout_s: int = 900
    reruns: int = 2
    shim: ShimConfig = field(default_factory=ShimConfig)


@dataclass
class ReportConfig:
    language: str = "ar"
    out_dir: str = "runs"


@dataclass
class LLMConfig:
    enabled: bool = True
    provider: str = "openai"
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    token_env: str = "OPENAI_API_KEY"
    max_retries: int = 3
    timeout_s: int = 60
    fallback_label: str = "needs-summary"

    @property
    def token(self) -> str | None:
        return os.environ.get(self.token_env) or None


@dataclass
class Config:
    repo: str = "."
    base: str = "main"
    head: str = "HEAD"
    mode: str = "local"
    github: GitHubConfig = field(default_factory=GitHubConfig)
    analysis: AnalysisConfig = field(default_factory=AnalysisConfig)
    selection: SelectionConfig = field(default_factory=SelectionConfig)
    runner: RunnerConfig = field(default_factory=RunnerConfig)
    report: ReportConfig = field(default_factory=ReportConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    source_path: str | None = None

    @property
    def repo_path(self) -> Path:
        return Path(self.repo).resolve()


DEFAULT_IGNORE = [
    "**/*.md", "**/*.txt", "docs/**", "Library/**", "Temp/**", "Logs/**",
    "obj/**", "Build/**", ".github/**", "**/*.png", "**/*.jpg", "**/*.psd",
]

DEFAULT_GLOBAL = [
    "ProjectSettings/**", "Packages/manifest.json", "Packages/packages-lock.json",
]


def _get(data: dict[str, Any], key: str, default: Any = None) -> Any:
    return data.get(key, default) if isinstance(data, dict) else default


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value]


def load_config(path: str | Path | None = None) -> Config:
    """Load config from YAML, falling back to defaults when the file is absent."""
    cfg = Config()
    if path is None:
        candidate = Path("patchimpact.yml")
        path = candidate if candidate.exists() else None

    data: dict[str, Any] = {}
    if path is not None:
        p = Path(path)
        if not p.exists():
            raise ConfigError(f"config file not found: {p}")
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:  # pragma: no cover - defensive
            raise ConfigError(f"invalid YAML in {p}: {exc}") from exc
        if not isinstance(data, dict):
            raise ConfigError(f"config root must be a mapping: {p}")
        cfg.source_path = str(p.resolve())

    cfg.repo = str(_get(data, "repo", cfg.repo))
    cfg.base = str(_get(data, "base", cfg.base))
    cfg.head = str(_get(data, "head", cfg.head))
    cfg.mode = str(_get(data, "mode", cfg.mode))
    if cfg.mode not in {"local", "github"}:
        raise ConfigError(f"mode must be 'local' or 'github', got {cfg.mode!r}")

    gh = _get(data, "github", {}) or {}
    cfg.github = GitHubConfig(
        repo=str(_get(gh, "repo", "")),
        token_env=str(_get(gh, "token_env", "GITHUB_TOKEN")),
        api_url=str(_get(gh, "api_url", "https://api.github.com")),
        labels=_as_list(_get(gh, "labels", ["patchimpact"])),
        dry_run=bool(_get(gh, "dry_run", True)),
        allow_live_issues=bool(_get(gh, "allow_live_issues", False)),
        max_issues_per_run=max(0, int(_get(gh, "max_issues_per_run", 10))),
    )

    an = _get(data, "analysis", {}) or {}
    cfg.analysis = AnalysisConfig(
        max_depth=int(_get(an, "max_depth", 3)),
        confidence_threshold=float(_get(an, "confidence_threshold", 0.5)),
        ignore=_as_list(_get(an, "ignore", DEFAULT_IGNORE)),
        global_paths=_as_list(_get(an, "global_paths", DEFAULT_GLOBAL)),
    )
    if not cfg.analysis.ignore:
        cfg.analysis.ignore = list(DEFAULT_IGNORE)
    if not cfg.analysis.global_paths:
        cfg.analysis.global_paths = list(DEFAULT_GLOBAL)
    if cfg.analysis.max_depth < 1:
        raise ConfigError("analysis.max_depth must be >= 1")

    sel = _get(data, "selection", {}) or {}
    cfg.selection = SelectionConfig(
        naming_convention=bool(_get(sel, "naming_convention", True)),
        coverage_map=_get(sel, "coverage_map"),
    )

    rn = _get(data, "runner", {}) or {}
    shim = _get(rn, "shim", {}) or {}
    cfg.runner = RunnerConfig(
        kind=str(_get(rn, "kind", "auto")),
        unity_path=str(_get(rn, "unity_path", "")),
        platform=str(_get(rn, "platform", "EditMode")),
        timeout_s=int(_get(rn, "timeout_s", 900)),
        reruns=int(_get(rn, "reruns", 2)),
        shim=ShimConfig(
            harness_dir=str(_get(shim, "harness_dir", "demo/harness")),
            source_globs=_as_list(_get(shim, "source_globs", ShimConfig().source_globs)),
            dotnet=str(_get(shim, "dotnet", "dotnet")),
            target_framework=str(_get(shim, "target_framework", "auto")),
        ),
    )
    if cfg.runner.kind not in {"auto", "unity", "shim"}:
        raise ConfigError("runner.kind must be auto, unity or shim")

    rp = _get(data, "report", {}) or {}
    cfg.report = ReportConfig(
        language=str(_get(rp, "language", "ar")),
        out_dir=str(_get(rp, "out_dir", "runs")),
    )
    if cfg.report.language not in {"ar", "en"}:
        raise ConfigError("report.language must be 'ar' or 'en'")

    llm = _get(data, "llm", {}) or {}
    cfg.llm = LLMConfig(
        enabled=bool(_get(llm, "enabled", True)),
        provider=str(_get(llm, "provider", "openai")),
        base_url=str(_get(llm, "base_url", "https://api.openai.com/v1")).rstrip("/"),
        model=str(_get(llm, "model", "gpt-4o-mini")),
        token_env=str(_get(llm, "token_env", "OPENAI_API_KEY")),
        max_retries=int(_get(llm, "max_retries", 3)),
        timeout_s=int(_get(llm, "timeout_s", 60)),
        fallback_label=str(_get(llm, "fallback_label", "needs-summary")),
    )
    return cfg
