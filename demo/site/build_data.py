"""Generate the static demo website's data bundle from real run artefacts.

Run from the repository root:

    python demo/site/build_data.py

Reads `runs-demo/<run-id>/{run.json,graph.json,issues/dryrun-*.json}` and writes
`demo/site/data.js` as `window.PATCHIMPACT_DATA = {...};` so the site works from
a local `file://` URL with no server and no fetch/CORS issues.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "runs-demo"
OUT = Path(__file__).resolve().parent / "data.js"

# Keyed by the first 7 chars of each scenario's head commit in demo-repo.
# run_all.py pins commit dates (COMMIT_EPOCH), so these SHAs are stable.
SCENARIOS = {
    "957062b": {
        "id": "S1",
        "title": "Damage formula regression",
        "kicker": "Real regression · 2 issues",
        "description": "Changing the armor formula makes two tests fail on head. PatchImpact selects 7 of 27 tests, runs base vs head, reruns the failures twice and opens two deduplicated issues.",
        "question": "Can we catch both failures without running the other 20 tests?",
        "accent": "red",
    },
    "75853ea": {
        "id": "S2",
        "title": "Prefab serialized field rename",
        "kicker": "GUID link · Unity-specific",
        "description": "Only a .prefab YAML file changes. The Script↔GUID map still reaches PlayerHealthBehaviour and flags the renamed `maximumHealth` field — invisible to a text-only diff.",
        "question": "Does an asset-only change still reach the right C# type?",
        "accent": "amber",
    },
    "5d3ca4b": {
        "id": "S3",
        "title": "Behaviour-preserving refactor",
        "kicker": "No regression",
        "description": "A refactor touches the same hot path, so the same 7 tests run — but base and head agree and no issue is opened.",
        "question": "Can it avoid false alarms when behaviour is unchanged?",
        "accent": "green",
    },
    "a1c4dd9": {
        "id": "S4",
        "title": "Docs-only change",
        "kicker": "Zero selection",
        "description": "README.md is classified as non-impactful. No test runs and no side effect is produced.",
        "question": "Can it stay silent when nothing can be affected?",
        "accent": "slate",
    },
    "dfd5d73": {
        "id": "S5",
        "title": "asmdef change → safety fallback",
        "kicker": "All 27 tests",
        "description": "Assembly definitions can invalidate everything. The deterministic fallback overrides selection and runs the full suite — no false exclusion.",
        "question": "When in doubt, does it choose coverage over speed?",
        "accent": "violet",
    },
    "6767f60": {
        "id": "S6",
        "title": "New code with no tests",
        "kicker": "Test gap surfaced",
        "description": "ComboSystem.cs is added without coverage. Zero tests run, but a test gap is reported instead of silently claiming success.",
        "question": "Does it admit what it cannot verify?",
        "accent": "cyan",
    },
}

FINGERPRINT_RE = re.compile(r"patchimpact-fingerprint:\s*([0-9a-f]+)")


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _issues_for(run_dir: Path, run: dict) -> list[dict]:
    drafts: list[dict] = []
    for path in sorted((run_dir / "issues").glob("dryrun-*-issue.json")):
        data = _read_json(path)
        body = str(data.get("body", ""))
        match = FINGERPRINT_RE.search(body)
        drafts.append({
            "title": data.get("title", ""),
            "labels": data.get("labels", []),
            "body": body,
            "fingerprint": match.group(1) if match else "",
        })
    actions = {item.get("test_id"): item for item in run.get("issues", [])}
    for draft in drafts:
        match = next(
            (a for a in actions.values() if a.get("fingerprint") == draft["fingerprint"]),
            None,
        )
        draft["action"] = (match or {}).get("action", "dry-run")
        draft["first_run"] = (match or {}).get("first_run", "")
    return drafts


def _scenario_payload(run_dir: Path, meta: dict) -> dict | None:
    run = _read_json(run_dir / "run.json")
    plan = run.get("plan") or {}
    metrics = run.get("metrics") or {}
    reduced = {
        "run_id": run.get("run_id"),
        "status": run.get("status"),
        "runner": run.get("runner"),
        "errors": run.get("errors", []),
        "metrics": metrics,
        "base_sha": plan.get("base_sha") or run.get("base_sha"),
        "head_sha": plan.get("head_sha") or run.get("head_sha"),
        "changed": [
            {
                "path": c.get("path"),
                "status": c.get("status"),
                "kind": c.get("kind"),
                "ignored": c.get("ignored", False),
                "reason": c.get("ignore_reason"),
                "is_test": c.get("is_test", False),
            }
            for c in plan.get("changed", [])
        ],
        "impact": plan.get("impact", []),
        "selection": [
            {
                "id": s.get("test", {}).get("id"),
                "name": s.get("test", {}).get("name"),
                "path": s.get("test", {}).get("path"),
                "mode": s.get("test", {}).get("mode"),
                "priority": s.get("priority"),
                "reason": s.get("reason"),
                "evidence": s.get("evidence", []),
            }
            for s in plan.get("selection", [])
        ],
        "excluded": plan.get("excluded", []),
        "gaps": plan.get("gaps", []),
        "fallback": plan.get("fallback", {}),
        "warnings": plan.get("warnings", []),
        "total_tests": plan.get("total_tests", metrics.get("total_tests", 0)),
        "results": [
            {
                "test_id": r.get("test_id"),
                "classification": r.get("classification"),
                "base_status": r.get("base_status"),
                "head_status": r.get("head_status"),
                "reruns": r.get("reruns", 0),
                "message": (r.get("message") or "")[:400],
                "suspects": r.get("suspects", []),
                "reasons": r.get("reasons", []),
            }
            for r in run.get("results", [])
        ],
        "decisions": run.get("decisions", []),
        "issues": _issues_for(run_dir, run),
    }
    reduced.update(meta)
    return reduced


def build() -> dict:
    scenarios: list[dict] = []
    graph: dict = {}
    for run_dir in sorted(RUNS.iterdir()):
        if not run_dir.is_dir() or not (run_dir / "run.json").exists():
            continue
        run = _read_json(run_dir / "run.json")
        head = str(run.get("head_sha") or "")[:7]
        meta = SCENARIOS.get(head)
        if meta is None:
            continue
        payload = _scenario_payload(run_dir, meta)
        if payload is not None:
            scenarios.append(payload)
        if not graph and (run_dir / "graph.json").exists():
            graph = _read_json(run_dir / "graph.json")

    scenarios.sort(key=lambda s: s["id"])
    avg = round(sum(s["metrics"].get("reduction_pct", 0) for s in scenarios) / len(scenarios), 1) if scenarios else 0
    return {
        "meta": {
            "repo": "ZyadKhaled-ZK/PatchImpact",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "total_tests": scenarios[0]["total_tests"] if scenarios else 0,
            "avg_reduction": avg,
            "scenario_count": len(scenarios),
            "unit_tests": 49,
            "seeded_regressions": sum(s["metrics"].get("regressions", 0) for s in scenarios),
        },
        "graph": graph,
        "scenarios": scenarios,
    }


def main() -> None:
    data = build()
    OUT.write_text(
        "/* Generated by demo/site/build_data.py — do not edit by hand. */\n"
        "window.PATCHIMPACT_DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.1f} KB, {len(data['scenarios'])} scenarios)")


if __name__ == "__main__":
    main()
