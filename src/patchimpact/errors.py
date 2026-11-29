"""Typed errors so the pipeline can distinguish *our* failures from environment ones."""

from __future__ import annotations

from typing import Any


class PatchImpactError(Exception):
    """Base class for all PatchImpact errors."""

    def __init__(self, message: str, **details: Any) -> None:
        super().__init__(message)
        self.message = message
        self.details: dict[str, Any] = details

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.message


class ConfigError(PatchImpactError):
    """Invalid or missing configuration."""


class GitError(PatchImpactError):
    """A git command failed."""


class GitHubError(PatchImpactError):
    """A GitHub API call failed."""


class IndexError_(PatchImpactError):
    """The Unity project could not be indexed."""


class RunnerError(PatchImpactError):
    """A test runner failed to produce results."""


class EnvironmentFailure(RunnerError):
    """The runner could not start at all (missing Unity, licence, dotnet...).

    This is *not* a regression: the run must be reported as an environment
    problem (SRS UC-1 alternative C).
    """


class BuildFailure(RunnerError):
    """The project under test does not compile.

    Also not a regression, but it *is* actionable, so it gets its own issue.
    """


class LLMError(PatchImpactError):
    """The LLM call failed or returned an unusable payload."""
