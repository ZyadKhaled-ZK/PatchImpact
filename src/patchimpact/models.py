"""Data model shared by every stage of the pipeline (SRS section 8)."""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def jsonable(value: Any) -> Any:
    """Recursively convert dataclasses / sets / paths into JSON-safe values."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: jsonable(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(jsonable(v) for v in value)
    if hasattr(value, "__fspath__"):
        return str(value)
    return value


def dumps(value: Any, indent: int = 2) -> str:
    return json.dumps(jsonable(value), ensure_ascii=False, indent=indent, sort_keys=False)


# --------------------------------------------------------------------------- #
# change model
# --------------------------------------------------------------------------- #

CHANGE_STATUSES = ("added", "modified", "deleted", "renamed")

#: Unity asset kinds we understand. Anything else is "other" and ignored.
KIND_BY_SUFFIX = {
    ".cs": "script",
    ".prefab": "prefab",
    ".unity": "scene",
    ".asmdef": "asmdef",
    ".asset": "asset",
    ".meta": "meta",
    ".json": "settings",
    ".yml": "settings",
    ".yaml": "settings",
    ".xml": "other",
    ".md": "other",
    ".png": "other",
    ".jpg": "other",
    ".psd": "other",
    ".txt": "other",
}

#: Kinds that can carry impact.
IMPACTFUL_KINDS = frozenset({"script", "prefab", "scene", "asmdef", "asset", "settings"})


def classify_path(path: str) -> str:
    """Map a repo-relative path to a coarse asset kind."""
    lowered = path.lower()
    if lowered.endswith(".meta"):
        inner = path[: -len(".meta")]
        return KIND_BY_SUFFIX.get(_suffix(inner), "other")
    if "/projectsettings/" in f"/{lowered}" or lowered.startswith("projectsettings/"):
        return "settings"
    if lowered.startswith("packages/") or "/packages/" in f"/{lowered}":
        return "settings"
    return KIND_BY_SUFFIX.get(_suffix(path), "other")


def _suffix(path: str) -> str:
    dot = path.rfind(".")
    return path[dot:].lower() if dot >= 0 else ""


@dataclass
class ChangedFile:
    path: str
    status: str                      # added | modified | deleted | renamed
    kind: str                        # script | prefab | scene | asmdef | asset | settings | other
    old_path: str | None = None
    is_test: bool = False
    ignored: bool = False
    ignore_reason: str | None = None

    @property
    def asset_path(self) -> str:
        """`.cs.meta` -> `.cs`; other paths unchanged."""
        return self.path[: -len(".meta")] if self.path.endswith(".meta") else self.path


# --------------------------------------------------------------------------- #
# graph
# --------------------------------------------------------------------------- #

@dataclass
class GraphNode:
    id: str                          # "script:Assets/Scripts/Core/Health.cs"
    kind: str                        # script | prefab | scene | asmdef | asset
    name: str
    path: str
    guid: str | None = None
    assembly: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class GraphEdge:
    src: str
    dst: str
    relation: str                    # uses | inherits | asset_ref | asmdef_ref | serialized_field
    weight: float = 0.85             # confidence contribution of traversing this edge
    detail: str = ""


@dataclass
class ImpactItem:
    node_id: str
    kind: str
    name: str
    path: str
    depth: int
    score: float
    confidence: float
    reasons: list[str] = field(default_factory=list)
    via: list[str] = field(default_factory=list)   # path of relations that produced it


# --------------------------------------------------------------------------- #
# tests
# --------------------------------------------------------------------------- #

@dataclass
class TestCase:
    id: str                          # "Ns.Class.Method"
    name: str                        # "Method"
    class_name: str
    namespace: str
    assembly: str
    path: str
    mode: str = "EditMode"           # EditMode | PlayMode
    attributes: list[str] = field(default_factory=list)
    covers: dict[str, float] = field(default_factory=dict)   # node_id -> link strength
    cover_reasons: dict[str, str] = field(default_factory=dict)
    identifiers: set[str] = field(default_factory=set)
    class_identifiers: set[str] = field(default_factory=set)

    @property
    def full_class(self) -> str:
        return f"{self.namespace}.{self.class_name}" if self.namespace else self.class_name


@dataclass
class TestSelection:
    test: TestCase
    priority: float
    reason: str
    evidence: list[str] = field(default_factory=list)


@dataclass
class ExcludedTest:
    test_id: str
    reason: str


@dataclass
class TestGap:
    node_id: str
    name: str
    path: str
    reason: str


# --------------------------------------------------------------------------- #
# results
# --------------------------------------------------------------------------- #

@dataclass
class TestOutcome:
    test_id: str
    status: str                      # passed | failed | skipped | not_run
    duration: float = 0.0
    message: str = ""
    stack_trace: str = ""
    run_index: int = 0


@dataclass
class ClassifiedResult:
    test_id: str
    base_status: str
    head_status: str
    classification: str              # regression | pre-existing | flaky | fixed | unverified
    reruns: int = 0
    duration: float = 0.0
    message: str = ""
    stack_trace: str = ""
    suspects: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def is_failure(self) -> bool:
        return self.classification in {"regression", "pre-existing", "unverified"}


@dataclass
class RunMetrics:
    total_tests: int = 0
    selected_tests: int = 0
    reduction_pct: float = 0.0
    regressions: int = 0
    pre_existing: int = 0
    flaky: int = 0
    unverified: int = 0
    duration_s: float = 0.0


# --------------------------------------------------------------------------- #
# run + plan
# --------------------------------------------------------------------------- #

@dataclass
class FallbackDecision:
    triggered: bool = False
    reason: str | None = None
    rule: str | None = None


@dataclass
class Plan:
    run_id: str
    repo: str
    base_sha: str
    head_sha: str
    base_ref: str
    head_ref: str
    created_at: str = field(default_factory=now_iso)
    changed: list[ChangedFile] = field(default_factory=list)
    impact: list[ImpactItem] = field(default_factory=list)
    selection: list[TestSelection] = field(default_factory=list)
    excluded: list[ExcludedTest] = field(default_factory=list)
    gaps: list[TestGap] = field(default_factory=list)
    fallback: FallbackDecision = field(default_factory=FallbackDecision)
    warnings: list[str] = field(default_factory=list)
    total_tests: int = 0

    @property
    def selected_ids(self) -> list[str]:
        return [s.test.id for s in self.selection]


@dataclass
class RunRecord:
    run_id: str
    repo: str
    base_sha: str
    head_sha: str
    status: str = "running"          # running | ok | degraded | failed | environment
    started_at: str = field(default_factory=now_iso)
    finished_at: str | None = None
    runner: str = ""
    plan: Plan | None = None
    results: list[ClassifiedResult] = field(default_factory=list)
    metrics: RunMetrics = field(default_factory=RunMetrics)
    issues: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    decisions: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class IssueDraft:
    fingerprint: str
    title: str
    body: str
    labels: list[str] = field(default_factory=list)
    test_id: str = ""
    classification: str = ""


def dedupe(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
