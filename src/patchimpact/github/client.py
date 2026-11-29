"""GitHub REST client (compare / issues / PR comments) with dry-run support.

Nothing in this module logs a token; `requests` is only used with headers built
from environment variables (NFR-4).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from ..errors import GitHubError
from ..logging import Logger

FINGERPRINT_MARKER = "<!-- patchimpact-fingerprint: {fp} -->"


@dataclass
class CompareFile:
    filename: str
    status: str                  # added | modified | removed | renamed
    previous_filename: str | None = None


class GitHubClient:
    def __init__(
        self,
        repo: str,
        token: str | None,
        *,
        api_url: str = "https://api.github.com",
        dry_run: bool = True,
        out_dir: Path | None = None,
        logger: Logger | None = None,
        timeout_s: int = 30,
    ) -> None:
        self.repo = repo
        self.token = token
        self.api_url = api_url.rstrip("/")
        self.dry_run = dry_run
        self.out_dir = Path(out_dir) if out_dir else None
        self.logger = logger
        self.timeout_s = timeout_s
        self._dry_counter = 0

    # ------------------------------------------------------------------ #
    # plumbing
    # ------------------------------------------------------------------ #
    @property
    def live(self) -> bool:
        return not self.dry_run and bool(self.repo) and bool(self.token)

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "patchimpact",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = path if path.startswith("http") else f"{self.api_url}{path}"
        try:
            resp = requests.request(
                method, url, headers=self._headers(), timeout=self.timeout_s, **kwargs
            )
        except requests.RequestException as exc:
            raise GitHubError(f"GitHub request failed: {exc.__class__.__name__}") from exc
        if resp.status_code >= 400:
            raise GitHubError(f"GitHub {method} {path} -> {resp.status_code}: {resp.text[:300]}")
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    def _dump(self, kind: str, payload: dict[str, Any]) -> Path:
        self._dry_counter += 1
        assert self.out_dir is not None
        self.out_dir.mkdir(parents=True, exist_ok=True)
        path = self.out_dir / f"dryrun-{self._dry_counter:03d}-{kind}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    # ------------------------------------------------------------------ #
    # read
    # ------------------------------------------------------------------ #
    def compare(self, base: str, head: str) -> list[CompareFile]:
        data = self._request("GET", f"/repos/{self.repo}/compare/{base}...{head}")
        files = []
        for item in data.get("files", []) if isinstance(data, dict) else []:
            status = item.get("status", "modified")
            status = {"removed": "deleted", "changed": "modified"}.get(status, status)
            files.append(CompareFile(
                filename=item.get("filename", ""),
                status=status,
                previous_filename=item.get("previous_filename"),
            ))
        return files

    def pull_request(self, number: int) -> dict[str, Any]:
        return self._request("GET", f"/repos/{self.repo}/pulls/{number}")

    def list_open_issues(self, labels: list[str], limit: int = 100) -> list[dict[str, Any]]:
        params = {"state": "open", "per_page": min(limit, 100)}
        if labels:
            params["labels"] = ",".join(labels)
        data = self._request("GET", f"/repos/{self.repo}/issues", params=params)
        return [i for i in (data or []) if "pull_request" not in i]

    def find_issue_by_fingerprint(self, fingerprint: str, labels: list[str]) -> int | None:
        marker = FINGERPRINT_MARKER.format(fp=fingerprint)
        if not self.live:
            return None
        for issue in self.list_open_issues(labels):
            if marker in (issue.get("body") or ""):
                return int(issue["number"])
        return None

    # ------------------------------------------------------------------ #
    # write
    # ------------------------------------------------------------------ #
    def create_issue(self, title: str, body: str, labels: list[str]) -> dict[str, Any]:
        payload = {"title": title, "body": body, "labels": labels}
        if not self.live:
            path = self._dump("issue", {"repo": self.repo, **payload}) if self.out_dir else None
            if self.logger:
                self.logger.info(f"[dry-run] issue: {title}")
            return {"number": None, "dry_run": True, "path": str(path) if path else None}
        data = self._request("POST", f"/repos/{self.repo}/issues", json=payload)
        if self.logger:
            self.logger.info(f"issue #{data.get('number')} created: {title}")
        return data

    def comment_on_pr(self, number: int, body: str) -> dict[str, Any]:
        if not self.live:
            if self.out_dir:
                self._dump("pr-comment", {"repo": self.repo, "pr": number, "body": body})
            return {"dry_run": True}
        return self._request("POST", f"/repos/{self.repo}/issues/{number}/comments", json={"body": body})

    def add_labels(self, number: int, labels: list[str]) -> None:
        if not self.live or not labels:
            return
        self._request("POST", f"/repos/{self.repo}/issues/{number}/labels", json={"labels": labels})
