"""Tests for config loading and validation."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.config import load_config  # noqa: E402
from patchimpact.errors import ConfigError  # noqa: E402


def test_defaults_when_no_file(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = load_config()
    assert cfg.base == "main"
    assert cfg.runner.kind == "auto"
    assert cfg.runner.shim.target_framework == "auto"
    assert cfg.report.language == "ar"
    assert cfg.github.dry_run is True


def test_load_yaml(tmp_path: Path):
    path = tmp_path / "patchimpact.yml"
    path.write_text(
        "repo: .\n"
        "base: develop\n"
        "analysis:\n"
        "  max_depth: 5\n"
        "  confidence_threshold: 0.7\n"
        "runner:\n"
        "  kind: shim\n"
        "report:\n"
        "  language: en\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.base == "develop"
    assert cfg.analysis.max_depth == 5
    assert cfg.analysis.confidence_threshold == 0.7
    assert cfg.runner.kind == "shim"
    assert cfg.report.language == "en"


def test_invalid_mode_raises(tmp_path: Path):
    path = tmp_path / "bad.yml"
    path.write_text("mode: invalid\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="mode"):
        load_config(path)


def test_invalid_language_raises(tmp_path: Path):
    path = tmp_path / "bad.yml"
    path.write_text("report:\n  language: fr\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="language"):
        load_config(path)


def test_missing_file_raises(tmp_path: Path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yml")
