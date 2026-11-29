# PatchImpact

Unity-aware CI agent that reads a commit/PR diff, computes change impact through a
**Script ↔ GUID ↔ Prefab/Scene** graph, selects only the tests that can possibly be
affected, runs them, classifies every failure (regression / pre-existing / flaky /
unverified), and opens a GitHub Issue — with an Arabic narration written by an LLM.

> Static analysis decides **which** tests run. The LLM only writes **how** the
> regression is described. No test-selection decision is ever delegated to AI.

---

## Why?

Unity projects routinely have hundreds of EditMode/PlayMode tests. Running all of
them on every PR is slow; running a hand-picked subset misses regressions.
PatchImpact builds a dependency graph from C# ASTs and Unity `.meta` GUIDs, then
walks the reverse edges from changed files to tests. It reports *why* every test
was selected and *why* every other test was excluded.

Measured on the bundled demo (6 scenarios, 27 tests): **70.4% average reduction**
while still catching every seeded regression. See [`demo/REPORT.md`](demo/REPORT.md).

---

## Architecture

```
diff → ProjectIndex → ScriptGraph → ImpactAnalysis → select_tests
                                                      ↓
                                         run (Unity CLI | dotnet shim)
                                                      ↓
                                       classify (base vs head + reruns)
                                                      ↓
                            fingerprint → LLM summary → GitHub Issue (or dry-run)
```

| Module | Responsibility |
|---|---|
| `gitops.py` | isolated `git worktree` per run for base & head |
| `unity/` | tree-sitter C# parser, `.meta` GUID map, asmdef, prefab/scene YAML |
| `analysis/` | graph construction, transitive impact closure, fallback rules |
| `selection/` | test discovery, coverage linking, explainable selection |
| `runner/` | dual runner: `UnityCliRunner` (CI) + `DotnetShimRunner` (no licence) |
| `results/` | NUnit3 XML parser, failure classification with batched reruns |
| `report/` | fingerprint dedup (local registry + GitHub search), LLM, rendering |

**Confidence model.** Seeds start at 1.0 (direct change). Edges carry weights:
GUID asset reference 0.95, direct script use 0.85, namespace use 0.55. Transitive
confidence is the product along the path. A test runs when
`max(link_strength × confidence) ≥ analysis.confidence_threshold` (default 0.5).

**Safety fallback.** All tests run when a global file (`ProjectSettings/**`,
`Packages/manifest.json`), an `.asmdef`, or a deleted referenced script changes, or
when the C# parser reports an error. This guarantees no false *exclusion*.

### Governance rails (typed decisions, audit, human control)

Every consequential step is an atomic decision recorded in
`runs/<run>/decisions.jsonl` and rendered to `runs/<run>/audit.md`:

| Decision kind | Actor | Rule |
|---|---|---|
| `state` / `scope` | static | isolated worktrees, path classification + ignore globs |
| `selection` / `fallback` | static | graph closure × confidence threshold; all-tests fallback |
| `runner` / `classification` | static | availability check, base-vs-head + deterministic reruns |
| `narration` | **llm only** | prose for issue bodies only; never scope or selection |
| `permission` / `publication` | rule | explicit opt-in, mode/repo/token, issue cap, fingerprint dedup |

Each record stores inputs, rule, actor, confidence, evidence, escalation flag and
side effect (`none` / `dry-run` / `github:create_issue` / `github:comment`).
`PermissionGate` refuses live publication unless `--live-issues` (or
`github.allow_live_issues`) is set, `mode=github`, `github.repo` and `GITHUB_TOKEN`
are present, and caps output at `github.max_issues_per_run` (default 10).
LLM degradation, build failures, unverified tests, fallbacks and test gaps all set
`escalated: true` — a human can see exactly which machine judgement needs review.

---

## Install

Python 3.12+, `git`, and either a Unity 2022.3 installation or `dotnet` 8/9/10.

```bash
git clone https://github.com/ZyadKhaled-ZK/PatchImpact.git
cd PatchImpact
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .
pip install pytest                  # only for running the test suite
```

---

## Quick start (no Unity licence required)

The bundled demo uses a tiny NUnit shim so the **entire pipeline** runs locally
with only the .NET SDK:

```bash
python demo/gen_meta.py                       # deterministic GUIDs
python demo/scenarios/run_all.py              # S1..S6 end-to-end
cat demo/REPORT.md
```

For a single scenario: `python demo/scenarios/run_all.py S1`.

---

## CLI

```bash
patchimpact run --repo . --base main --head HEAD --config patchimpact.yml
patchimpact run --plan-only                 # just the plan, no tests
patchimpact metrics --out runs              # aggregate reduction/recall
patchimpact --help
```

Exit codes: `0` ok · `1` regressions found · `2` environment/build/runner error ·
`3` config error.

`patchimpact.yml` (see [`patchimpact.example.yml`](patchimpact.example.yml)):

```yaml
repo: .
base: main
head: HEAD
mode: local                     # local | github
github:
  repo: owner/name
  dry_run: true                 # false to create real issues
  allow_live_issues: false      # real writes need --live-issues OR true here
  max_issues_per_run: 10        # bound side effects per run
analysis:
  max_depth: 3
  confidence_threshold: 0.5
runner:
  kind: auto                    # auto | unity | shim
  unity_path: ""
  platform: EditMode
  reruns: 2
  shim:
    harness_dir: demo/harness
    target_framework: auto
report:
  language: ar                  # ar | en
  out_dir: runs
llm:
  enabled: true
  model: gpt-4o-mini
  token_env: OPENAI_API_KEY
```

Run artefacts land in `runs/<timestamp>-<sha>/`: `plan.json`, `plan.md`,
`graph.json`, `run.json`, `report.md`, `decisions.jsonl`, `audit.md`, `issues/`,
`results/`, `logs/run.jsonl`. Fingerprints persist in `runs/issue-registry.json`
so re-runs never create duplicate issues.

For the hackathon submission, see [`demo/SUBMISSION.md`](demo/SUBMISSION.md).
For a one-page on-screen runbook, open [`demo/RUNBOOK.html`](demo/RUNBOOK.html).
For the interactive English-language website that visualises real run data in the browser, open [`demo/site/index.html`](demo/site/index.html).

---

## LLM policy

`OPENAI_API_KEY` is required for narration. If it is missing, invalid, or the API
fails after `max_retries`, PatchImpact **never loses a regression**: it falls back
to a deterministic Arabic template, adds the `needs-summary` label, and marks
`run.status = degraded`. Secrets are redacted from all logs (`logging.redact`).

---

## GitHub Actions

Two workflows are included:

- `.github/workflows/patchimpact.yml` — on PR/push: runs the agent, uploads artefacts.
- `.github/workflows/unity-full.yml` — nightly/manual: full EditMode suite via GameCI.

Required repository secrets:

| Secret | Purpose |
|---|---|
| `UNITY_LICENSE` | GameCI activation for Unity 2022.3.22f1 |
| `OPENAI_API_KEY` | LLM issue narration |

`GITHUB_TOKEN` is provided automatically; the workflow grants `issues: write` and
`pull-requests: write`.

---

## Tests

```bash
python -m pytest tests -q      # 49 unit + pipeline + governance tests
python demo/scenarios/run_all.py   # 6 demo scenarios (needs dotnet)
```

---

## Known limitations

- Unity is not bundled. The shim runner compiles only pure-C# sources listed in
  `runner.shim.source_globs`; `MonoBehaviour` wrappers are intentionally excluded.
- The shim skips `[UnityTest]` coroutines; use the Unity runner for PlayMode.
- Coverage links are inferred from identifiers/naming; an explicit
  `selection.coverage_map` can be supplied for higher precision.
- Issue dedup relies on a fingerprint in the issue body plus a local registry;
  issues created outside PatchImpact are not matched.

---

## Status

Implemented: FR-1…FR-37, NFR-1…NFR-11 (simplified IEEE 29148 SRS), demo scenarios
S1–S6, dual runner, LLM degradation policy, GitHub issue creation with dedup.
