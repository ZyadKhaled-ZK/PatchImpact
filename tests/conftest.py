"""Shared pytest fixtures for PatchImpact unit tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.config import Config  # noqa: E402
from patchimpact.models import (  # noqa: E402
    ChangedFile, ImpactItem, TestCase, TestOutcome,
)


@pytest.fixture
def cfg() -> Config:
    return Config()


@pytest.fixture
def sample_test() -> TestCase:
    return TestCase(
        id="PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor",
        name="Compute_HalfArmor",
        class_name="DamageCalculatorTests",
        namespace="PatchImpact.Tests",
        assembly="PatchImpact.Tests",
        path="Assets/Tests/EditMode/DamageCalculatorTests.cs",
        covers={"script:Assets/Scripts/Core/DamageCalculator.cs": 1.0},
        cover_reasons={
            "script:Assets/Scripts/Core/DamageCalculator.cs": "بيستخدم DamageCalculator"
        },
    )


@pytest.fixture
def sample_impact() -> ImpactItem:
    return ImpactItem(
        node_id="script:Assets/Scripts/Core/DamageCalculator.cs",
        kind="script",
        name="DamageCalculator",
        path="Assets/Scripts/Core/DamageCalculator.cs",
        depth=0,
        score=1.0,
        confidence=1.0,
        reasons=["الملف اتغيّر مباشرة"],
    )


@pytest.fixture
def passed() -> dict[str, TestOutcome]:
    return {
        "PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor": TestOutcome(
            test_id="PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor",
            status="passed",
        )
    }


@pytest.fixture
def failed() -> dict[str, TestOutcome]:
    return {
        "PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor": TestOutcome(
            test_id="PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor",
            status="failed",
            message="AssertionException: Expected: 50 But was: 62",
            stack_trace="at DamageCalculatorTests.Compute_HalfArmor()",
        )
    }


@pytest.fixture
def tmp_git_repo(tmp_path: Path) -> Path:
    """A minimal git repo with two commits for pipeline/gitops tests."""
    import subprocess

    def run(*args: str) -> None:
        subprocess.run(["git", *args], cwd=str(tmp_path), check=True,
                       capture_output=True, text=True)

    run("init", "-b", "main")
    run("config", "user.email", "test@patchimpact.local")
    run("config", "user.name", "PatchImpact Tests")
    (tmp_path / "README.md").write_text("base\n", encoding="utf-8")
    run("add", "-A")
    run("commit", "-m", "base")
    return tmp_path
