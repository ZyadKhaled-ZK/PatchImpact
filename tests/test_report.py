"""Fingerprint stability, IssueRegistry and publish-drafts deduplication."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patchimpact.github.client import GitHubClient  # noqa: E402
from patchimpact.models import IssueDraft  # noqa: E402
from patchimpact.report.fingerprint import failure_type, fingerprint  # noqa: E402
from patchimpact.report.issue import IssueRegistry, publish_drafts  # noqa: E402
from patchimpact.storage import RunStore  # noqa: E402


def test_failure_type_extraction():
    assert failure_type("AssertionException: bad") == "AssertionException"
    assert failure_type("System.ArgumentOutOfRangeException: nope") == "ArgumentOutOfRangeException"
    assert failure_type("plain message") == "Assertion"


def test_fingerprint_stable_ignores_volatile_numbers():
    a = fingerprint("T1", "regression", "AssertionException: expected 5", ["a.cs"])
    b = fingerprint("T1", "regression", "AssertionException: expected 999", ["a.cs"])
    assert a == b


def test_fingerprint_changes_with_suspect_or_classification():
    base = fingerprint("T1", "regression", "msg", ["a.cs"])
    assert base != fingerprint("T1", "regression", "msg", ["b.cs"])
    assert base != fingerprint("T1", "pre-existing", "msg", ["a.cs"])


def test_registry_roundtrip(tmp_path: Path):
    path = tmp_path / "registry.json"
    registry = IssueRegistry(path)
    assert registry.get("fp") is None
    registry.put("fp", {"number": 42, "run_id": "r1"})
    assert registry.get("fp")["number"] == 42
    # New instance reads from disk
    assert IssueRegistry(path).get("fp")["run_id"] == "r1"


def test_registry_survives_corrupt_file(tmp_path: Path):
    path = tmp_path / "registry.json"
    path.write_text("not json", encoding="utf-8")
    registry = IssueRegistry(path)
    assert registry.get("anything") is None


def _draft(fp: str = "fp-1") -> IssueDraft:
    return IssueDraft(
        fingerprint=fp, title="[regression] T1", body="body",
        labels=["patchimpact", "regression"], test_id="T1", classification="regression",
    )


def _store(tmp_path: Path) -> RunStore:
    return RunStore.create(tmp_path / "runs", "test-run")


def test_publish_creates_and_records_in_registry(tmp_path: Path):
    registry = IssueRegistry(tmp_path / "registry.json")
    client = MagicMock(spec=GitHubClient)
    client.find_issue_by_fingerprint.return_value = None
    client.create_issue.return_value = {"number": None, "dry_run": True}

    records = publish_drafts([_draft()], client, _store(tmp_path), registry=registry)
    assert records[0]["action"] == "dry-run"
    assert registry.get("fp-1")["source"] == "dry-run"
    assert client.create_issue.call_count == 1


def test_publish_deduplicates_locally_without_api(tmp_path: Path):
    registry = IssueRegistry(tmp_path / "registry.json")
    registry.put("fp-1", {"number": 7, "run_id": "old-run", "source": "github"})
    client = MagicMock(spec=GitHubClient)

    records = publish_drafts([_draft()], client, _store(tmp_path), registry=registry)
    assert records[0]["action"] == "deduplicated-local"
    assert records[0]["first_run"] == "old-run"
    client.find_issue_by_fingerprint.assert_not_called()
    client.create_issue.assert_not_called()


def test_publish_deduplicates_via_github_and_caches(tmp_path: Path):
    registry = IssueRegistry(tmp_path / "registry.json")
    client = MagicMock(spec=GitHubClient)
    client.find_issue_by_fingerprint.return_value = 99

    records = publish_drafts([_draft()], client, _store(tmp_path), registry=registry)
    assert records[0]["action"] == "deduplicated"
    assert records[0]["number"] == 99
    assert registry.get("fp-1")["number"] == 99
    client.create_issue.assert_not_called()
