<p align="center">
  <img src="docs/assets/banner.webp" alt="PatchImpact: an annotated drafting-paper schematic showing the S1 impact chain from changed DamageCalculator.cs to CombatResolver.cs, PlayerHealthBehaviour.cs and Player.prefab plus the 7 of 27 selected tests" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ZyadKhaled-ZK/PatchImpact/actions/workflows/patchimpact.yml">
    <img src="https://github.com/ZyadKhaled-ZK/PatchImpact/actions/workflows/patchimpact.yml/badge.svg?branch=main" alt="CI status">
  </a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/tests-49%20passing-2ea44f?style=flat-square&logo=pytest&logoColor=white" alt="49 tests passing">
  <img src="https://img.shields.io/badge/demo%20scenarios-6%2F6%20pass-2ea44f?style=flat-square" alt="6 of 6 demo scenarios pass">
  <img src="https://img.shields.io/badge/avg%20test%20reduction-70.4%25-d94f29?style=flat-square" alt="Average test reduction 70.4 percent">
  <img src="https://img.shields.io/badge/Unity-2022.3%20LTS-000000?style=flat-square&logo=unity&logoColor=white" alt="Unity 2022.3 LTS">
  <img src="https://img.shields.io/badge/.NET%20shim%20runner-512bd4?style=flat-square&logo=dotnet&logoColor=white" alt=".NET shim runner">
</p>

# PatchImpact

A **Unity-aware CI agent** that reads a commit or PR diff, computes change impact through a **Script ↔ GUID ↔ Prefab/Scene** graph, selects only the tests that can possibly be affected, runs them, classifies every failure (regression / pre-existing / flaky / unverified), and opens a GitHub issue with an **Arabic narration written by an LLM**.

> Static analysis decides **which** tests run. The LLM only writes **how** the regression is described. No test-selection decision is ever delegated to AI.

| | |
|---|---|
| **Input** | a git range (`base..head`) or PR number, plus a `patchimpact.yml` config |
| **Output** | a per-run folder: test plan, impact graph, run results, `audit.md`, `decisions.jsonl`, issue drafts (or live GitHub issues) |
| **Measured on the bundled demo** | 6 scenarios · 27 tests · **70.4% average test reduction** · both seeded regressions caught |
| **Verified locally and in CI** | 49 Python tests + the full S1–S6 pipeline through the dotnet shim runner (no Unity licence needed) |
| **Unity path** | `runner.kind: unity` drives a licensed Unity 2022.3 EditMode run; the nightly GameCI suite stays skipped until Unity secrets are added (see [Testing and CI](#testing-and-ci)) |

---

## Table of contents

- [Screenshots](#screenshots)
- [The problem](#the-problem)
- [How it works](#how-it-works)
- [Impact graph and confidence model](#impact-graph-and-confidence-model)
- [Explainable test selection](#explainable-test-selection)
- [Demo results](#demo-results)
- [Governance rails](#governance-rails)
- [LLM policy](#llm-policy)
- [Interactive demo site](#interactive-demo-site)
- [Quick start](#quick-start)
- [CLI](#cli)
- [Configuration](#configuration)
- [Run artefacts](#run-artefacts)
- [Testing and CI](#testing-and-ci)
- [Project structure](#project-structure)
- [Honest limitations](#honest-limitations)
- [Roadmap](#roadmap)
- [Credits](#credits)
- [Author](#author)

---

## Screenshots

Every image below is a **real capture** of `demo/site/index.html` rendered by headless Chromium (1440 px viewport), reading `demo/site/data.js` generated from real `runs-demo/` artefacts. Click any image to open it full size.

<p align="center">
  <a href="docs/screenshots/overview.webp">
    <img src="docs/screenshots/overview.webp" alt="PatchImpact demo site overview for scenario S1: 7 of 27 tests selected, 74.1% work avoided, 2 regressions found, changed file DamageCalculator.cs and decision pulse" width="100%">
  </a>
</p>

<p align="center">
  <a href="docs/screenshots/impact-graph.webp">
    <img src="docs/screenshots/impact-graph.webp" alt="Impact graph view: 26 nodes in columns (assets, unity layer, gameplay, core scripts, assemblies, tests) with the S1 impact closure highlighted and the DamageCalculator detail panel open" width="100%">
  </a>
</p>

The **Impact graph** view puts assets, Unity scripts, gameplay code, core scripts, assemblies and EditMode tests in separate columns. With *Highlight impacted* on, only the scenario's impact closure stays bright: in S1 the amber edges run from `DamageCalculator.cs` to `CombatResolver.cs`, `PlayerHealthBehaviour.cs` and the seven selected tests. Clicking any node (or tabbing to it and pressing **Enter**) fills the detail panel with its kind, path, GUID, assembly, link count and confidence evidence.

<p align="center">
  <a href="docs/screenshots/test-plan.webp">
    <img src="docs/screenshots/test-plan.webp" alt="Test plan view: 7 selected tests with priority 85% and evidence chips showing the graph path to DamageCalculator.cs" width="100%">
  </a>
</p>

The **Test plan** view lists each selected test with its priority and the evidence path that selected it. The *Excluded* and *Test gaps* tabs show the other side of the ledger (see [test-gaps.webp](docs/screenshots/test-gaps.webp) for S6's uncovered `ComboSystem`).

| Decision flow | Audit ledger |
|:---:|:---:|
| <a href="docs/screenshots/decision-flow.webp"><img src="docs/screenshots/decision-flow.webp" alt="Decision flow view: six stages from Diff and state to Govern and publish, with the publication decisions listed" width="100%"></a> | <a href="docs/screenshots/audit-ledger.webp"><img src="docs/screenshots/audit-ledger.webp" alt="Audit ledger view: 8 typed decisions for S1 with rule, actor, confidence, escalation flag and side effect" width="100%"></a> |
| **Issues** | **Scenarios** |
| <a href="docs/screenshots/issues.webp"><img src="docs/screenshots/issues.webp" alt="Issues view: two dry-run regression issue drafts with labels patchimpact, regression and needs-summary" width="100%"></a> | <a href="docs/screenshots/scenarios.webp"><img src="docs/screenshots/scenarios.webp" alt="Scenarios view: six acceptance cards with selection, reduction and regression counts" width="100%"></a> |

---

## The problem

Unity projects routinely have hundreds of EditMode and PlayMode tests. Running all of them on every PR is slow; running a hand-picked subset misses regressions — especially regressions that do not start in C# at all. Renaming a serialized field in a `.prefab` touches no `.cs` file, yet it breaks the script that the prefab references through a `.meta` GUID.

PatchImpact handles both cases with one mechanism: it builds a dependency graph from C# syntax trees, `.meta` GUIDs, `.asmdef` files and prefab/scene YAML, then walks the reverse edges from the changed files to the tests. It reports **why every selected test was selected and why every other test was excluded**, and when the graph cannot be trusted it falls back to running the whole suite instead of guessing.

---

## How it works

```mermaid
flowchart LR
    A["git diff<br/>base vs head"] --> B["ProjectIndex<br/>C# AST, .meta GUIDs, asmdef, prefab/scene YAML"]
    B --> C["ScriptGraph<br/>26 nodes / 105 edges in the demo"]
    C --> D["ImpactAnalysis<br/>reverse closure with edge-weighted confidence"]
    D -->|"score at or above 0.5"| E["select_tests"]
    D -->|"global file, asmdef, deleted reference, parse error"| F["Fallback:<br/>run all tests"]
    E --> G["Runner<br/>Unity CLI or dotnet shim"]
    F --> G
    G --> H["Classify<br/>base vs head plus up to 2 reruns"]
    H --> I["Fingerprint and LLM narration<br/>prose only"]
    I --> J["PermissionGate<br/>drafts or GitHub issues"]
```

The pipeline is six bounded stages. Each one records typed decisions instead of free-form log lines:

| # | Stage | What happens | Decision kinds recorded |
|:-:|:--|:--|:--|
| 01 | **Diff & state** | Two isolated `git worktree`s (base and head); changed paths are classified and filtered by ignore globs | `state`, `scope` |
| 02 | **Index & graph** | tree-sitter parses every C# file; `.meta` files map GUIDs to assets; `.asmdef` files map scripts to assemblies; prefab/scene YAML is scanned for script GUIDs and serialized field names | — |
| 03 | **Impact** | Seeds, reverse transitive closure (default `max_depth: 3`) and fallback triggers | `fallback` (only when triggered) |
| 04 | **Selection** | Every test's strongest link `strength × confidence` is compared with `confidence_threshold` (default `0.5`) | `selection` |
| 05 | **Run & classify** | Selected tests run on head, the same tests run on base, failing tests are re-run (`reruns: 2`) and classified as regression, pre-existing, flaky or unverified | `runner`, `classification` |
| 06 | **Govern & publish** | Fingerprints deduplicate issues, narration is generated (LLM or template), and `PermissionGate` decides whether anything is written to GitHub | `narration`, `permission`, `publication` |

| Module | Responsibility |
|---|---|
| `gitops.py` | isolated git worktrees for base and head |
| `unity/` | C# parser, `.meta` GUID map, `.asmdef` parsing, prefab/scene YAML |
| `analysis/` | project index, script graph, impact closure, fallback rules |
| `selection/` | test discovery, coverage linking, explainable selection |
| `runner/` | `UnityCliRunner` (licensed Unity) and `DotnetShimRunner` (pure-C# NUnit shim) |
| `results/` | NUnit3 XML parsing, failure classification with deterministic reruns |
| `report/` | fingerprint dedup, LLM narrator with template fallback, Markdown rendering, issue drafting |
| `governance.py` | typed decision records, audit ledger, `PermissionGate` |

---

## Impact graph and confidence model

The demo project has **26 nodes** (18 scripts, 3 prefabs, 1 scene, 4 assemblies) and **105 edges**. Each edge carries a weight that reflects how strongly a change can travel along it:

| Relation | Example | Weight |
|:--|:--|:--:|
| `asset_ref` (GUID reference) | `Player.prefab` → `PlayerHealthBehaviour.cs` | 0.95 |
| `uses` (direct script reference) | `CombatResolver.cs` → `DamageCalculator.cs` | 0.85 |
| `asmdef_ref` (assembly reference) | `PatchImpact.Gameplay.asmdef` → `PatchImpact.Core.asmdef` | 0.70 |
| `namespace_use` (same-namespace use) | `GameBootstrap.cs` → `DamageCalculator.cs` | 0.55 |
| `member_of` (file → assembly) | `DamageCalculator.cs` → `PatchImpact.Core.asmdef` | 1.00 |

- **Seeds.** A changed script seeds its own node at `1.0`. A changed prefab or scene follows the GUID to the script it serializes and seeds that script at `0.95`.
- **Transitive confidence** is the product along the path: `DamageCalculator.cs` (1.0) → `CombatResolver.cs` (0.85) → `PlayerHealthBehaviour.cs` (0.7225) → `Player.prefab` (0.6864).
- **Test coverage links** carry their own strength: `0.95` for an explicit `selection.coverage_map` entry, `0.85` for a direct reference inside the test method, `0.60` for a class-level reference and `0.50` for a `FooTests` ↔ `Foo` naming-convention match.
- **Selection rule.** A test runs when `max(link_strength × confidence) ≥ confidence_threshold`. In S1, `DamageCalculatorTests` scores `0.85 × 1.0 = 0.85` and `CombatResolverTests` scores `0.85 × 0.85 = 0.722`; every excluded test shows its best score next to the threshold (for example `0.23 < 0.50`).

**Safety fallback.** Some changes cannot be bounded by the graph, so PatchImpact runs **all** tests instead of risking a false exclusion:

| Trigger | Rule |
|:--|:--|
| Global file changed (`ProjectSettings/**`, `Packages/manifest.json`, `Packages/packages-lock.json`, configurable in `analysis.global_paths`) | `global_change` |
| Any `.asmdef` changed | `asmdef_change` |
| A project settings asset changed | `settings_change` |
| A deleted script is still referenced by an asset | `deleted_script_referenced` |
| The C# parser reports an error in a changed script | `parse_error` |

---

## Explainable test selection

- **Selected tests** carry a priority, the evidence path that chose them, and an Arabic reason. The S1 example: *"5 tests from `DamageCalculatorTests` and 2 from `CombatResolverTests` are enough to catch both regressions; the other 20 tests are excluded with a reason each."*
- **Excluded tests** are not silently dropped: each one is listed with why it was excluded (weak link below threshold, linked to unaffected code, or no path to the change at all).
- **Test gaps** are surfaced when changed code has no covering test. In S6, `ComboSystem.cs` is added with zero tests; the run selects nothing, opens nothing, and reports a test gap for `ComboSystem.cs` instead of claiming success.
- **Changed test files** are always selected (`priority 1.0`), because the test itself is part of the patch.

---

## Demo results

The bundled Unity 2D mini-game has **27 EditMode tests**. `python demo/scenarios/run_all.py` runs all six scenarios through the real pipeline using the dotnet shim and checks each outcome. Full report: [`demo/REPORT.md`](demo/REPORT.md).

| Scenario | Change | Tests selected | Suite avoided | Regressions caught | Issue drafts | Status |
|:--|:--|:--:|:--:|:--:|:--:|:--|
| **S1** | Armor formula changed in `DamageCalculator.cs` | 7 / 27 | 74.1% | **2 of 2** | 2 | `degraded` (offline LLM → template, see note) |
| **S2** | Serialized field renamed in `Player.prefab` (asset-only) | 7 / 27 | 74.1% | 0 | 0 | `ok` — impact reaches `PlayerHealthBehaviour.cs` through the GUID |
| **S3** | Behaviour-preserving refactor of `Health.cs` | 7 / 27 | 74.1% | 0 | 0 | `ok` — false-alarm check passes |
| **S4** | `README.md` only | 0 / 27 | 100% | 0 | 0 | `ok` — nothing runs, nothing is opened |
| **S5** | `PatchImpact.Gameplay.asmdef` changed | 27 / 27 | 0% | 0 | 0 | `ok` — fallback overrides selection |
| **S6** | `ComboSystem.cs` added with no tests | 0 / 27 | 100% | 0 | 0 | `ok` — test gap reported for `ComboSystem.cs` |

**Average test reduction across the six scenarios: 70.4%** (`(74.1 + 74.1 + 74.1 + 100 + 0 + 100) / 6`).

S1 details, from `demo/site/data.js`:

- **Impact closure:** 16 nodes — `DamageCalculator.cs` (confidence 1.0, depth 0), `CombatResolver.cs` and `DamageCalculatorTests.cs` (0.85, depth 1), `PlayerHealthBehaviour.cs` and `CombatResolverTests.cs` (0.7225, depth 2), `Player.prefab` (0.6864, depth 3), down to weak links such as `GameBootstrap.cs` (0.55).
- **Selected tests:** the 5 `DamageCalculatorTests` (`Compute_AppliesMultiplier`, `Compute_ClampsToMinimumOne`, `Compute_HalfArmor_HalvesDamage`, `Compute_NegativeArmor_TreatedAsZero`, `Compute_NoArmor_ReturnsBase`) and 2 `CombatResolverTests` (`ApplyDamage_DeadTarget_ReturnsZero`, `ApplyDamage_WithArmor_UsesCalculator`).
- **Regressions caught:** `DamageCalculatorTests.Compute_HalfArmor_HalvesDamage` and `CombatResolverTests.ApplyDamage_WithArmor_UsesCalculator` — both pass on base, fail on head, and were re-run twice before being classified as regressions.
- **Excluded:** 20 tests, each with a written reason.

> **Why is S1 `degraded`?** The demo scenarios run with `use_llm=True` but without an `OPENAI_API_KEY`. That is the designed offline path, not a failure: the run still catches both regressions and writes both issue drafts, narration falls back to the deterministic Arabic template, and the issues are labelled `needs-summary`. A run with a working key produces `status: ok` and LLM narration.

---

## Governance rails

Every consequential step is an atomic decision written to `runs/<run>/decisions.jsonl` and rendered to `runs/<run>/audit.md`. Each record stores inputs, rule, actor, confidence, evidence, an escalation flag and the side effect that was (or was not) taken.

| Decision kind | Actor | Rule |
|:--|:--|:--|
| `state` / `scope` | `static` | isolated worktrees; path classification and ignore globs |
| `selection` / `fallback` | `static` | graph closure × confidence threshold; all-tests fallback |
| `runner` / `classification` | `static` | runner availability check; base-vs-head comparison plus deterministic reruns |
| `narration` | `llm` (or `template`) | prose for issue bodies only — never scope or selection |
| `permission` / `publication` | `rule` | explicit opt-in, mode/repo/token checks, issue cap, fingerprint dedup |

- **PermissionGate.** Live publication is refused unless `--live-issues` (or `github.allow_live_issues: true`) is set **and** `mode: github` **and** `github.repo` **and** the token env var (`GITHUB_TOKEN`) are present. Without all of that, drafts are written to `runs/<run>/issues/` only.
- **Bounded side effects.** `github.max_issues_per_run` (default 10) caps how many issues a single run can open.
- **Deduplication.** Each issue body embeds a fingerprint (hash of test id, classification, exception type and top suspect) and the run checks a local registry plus GitHub search, so re-running the same regression never opens a duplicate issue.
- **Human escalation.** Fallbacks, an unavailable runner, LLM narration degradation, `PermissionGate` denials, and issue drafts classified `unverified` or `build-failure` set `escalated: true` so a reviewer can see exactly which machine judgements need a human.

---

## LLM policy

- `OPENAI_API_KEY` is required for LLM narration; model and endpoint come from `llm.model` (default `gpt-4o-mini`) and `llm.base_url`.
- If the key is missing, invalid, or the API fails after `llm.max_retries`, PatchImpact **never loses a regression**: it falls back to a deterministic Arabic template, adds the `llm.fallback_label` label (`needs-summary`), and marks the run `status: degraded`.
- The LLM is not given the ability to change scope, selection, classification or publication. It receives the classified failures and returns Arabic prose for the issue body.
- Secrets are redacted from all logs (`logging.redact`).

---

## Interactive demo site

[`demo/site/index.html`](demo/site/index.html) is a self-contained, offline, English-language site that visualises the real run artefacts — open the file directly in any browser (no server, no build step, no network). It reads a generated bundle (`demo/site/data.js`), never hand-edited data.

| View | What it shows |
|:--|:--|
| **Overview** | KPI cards, scenario question, changed files, decision pulse |
| **Decision flow** | The six stages with the exact decisions each stage produced |
| **Impact graph** | All 26 nodes and 105 edges (83 links after merging parallel edges), highlight toggle, click/Enter node inspection |
| **Test plan** | Selected / Excluded / Test gaps tabs with search and evidence chips |
| **Audit ledger** | Every decision with rule, actor, confidence, escalation and expandable raw JSON |
| **Issues** | Dry-run issue drafts with labels, fingerprints and the raw generated body |
| **Scenarios** | The six acceptance cards; selecting one reloads every view |

Regenerate the bundle after a fresh demo run:

```bash
python demo/scenarios/run_all.py     # writes runs-demo/<run-id>/...
python demo/site/build_data.py       # reads runs-demo/ and rewrites demo/site/data.js
```

`build_data.py` maps each run to S1–S6 by the first 7 characters of its head commit. `run_all.py` pins commit dates (`COMMIT_EPOCH`), so each scenario branch keeps the same head SHA on every machine and every re-run; the bundle always resolves all six scenarios.

---

## Quick start

**Prerequisites:** Python 3.11+ and `git`; a .NET SDK (8 or newer) for the shim runner, or Unity 2022.3 LTS if you want to use the Unity CLI runner.

```bash
git clone https://github.com/ZyadKhaled-ZK/PatchImpact.git
cd PatchImpact
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Run the whole demo without a Unity licence:

```bash
python demo/scenarios/run_all.py   # S1..S6 end to end, prints ALL PASSED and writes demo/REPORT.md
python demo/site/build_data.py     # refresh demo/site/data.js
```

Open `demo/site/index.html` in a browser to explore the results. A single scenario works too: `python demo/scenarios/run_all.py S1`.

Use PatchImpact on another repository:

```bash
patchimpact plan --repo path/to/unity-project --base main --head HEAD --config patchimpact.yml
patchimpact run  --repo path/to/unity-project --base main --head HEAD --config patchimpact.yml
```

`runner.kind: auto` picks the Unity CLI when `runner.unity_path` points at a licensed editor and falls back to the shim otherwise. Force either with `--runner unity` or `--runner shim`.

---

## CLI

| Command | What it does |
|:--|:--|
| `patchimpact plan` | Analyse a change and print the test plan — no Unity needed. `--json` prints `plan.json` |
| `patchimpact run` | Full pipeline: plan → run → classify → report → issue |
| `patchimpact report --run <id>` | Re-print a stored run report |
| `patchimpact graph` | Dump the dependency graph as JSON (`--out graph.json`) |
| `patchimpact metrics` | Aggregate test-reduction / recall metrics across stored runs (`--write` also writes `metrics.md`) |

Common flags for `plan` and `run`: `--repo`, `--base`, `--head`, `--config`, `--out`, `--runner {auto,unity,shim}`, `--pr <number>`, `--dry-run-issues`, `--live-issues`, `--no-llm`, `--keep-worktrees`, `--verbose`.

**Exit codes:** `0` ok · `1` regressions found · `2` environment / build / runner error · `3` config error.

---

## Configuration

Copy [`patchimpact.example.yml`](patchimpact.example.yml) to `patchimpact.yml` and edit. Condensed example:

```yaml
repo: .
base: main
head: HEAD
mode: local                     # local | github
github:
  repo: owner/name              # required for mode: github
  dry_run: true                 # false allows drafts to become real issues
  allow_live_issues: false      # real writes also need --live-issues
  max_issues_per_run: 10
analysis:
  max_depth: 3
  confidence_threshold: 0.5
  ignore: ["**/*.md", "docs/**", "Library/**", "Temp/**", "obj/**", "Build/**", ".github/**"]
  global_paths: ["ProjectSettings/**", "Packages/manifest.json", "Packages/packages-lock.json"]
selection:
  naming_convention: true
  coverage_map: null            # optional JSON: {"Test.Name": ["Assets/Scripts/Foo.cs"]}
runner:
  kind: auto                    # auto | unity | shim
  unity_path: ""
  platform: EditMode            # EditMode | PlayMode
  timeout_s: 900
  reruns: 2
  shim:
    harness_dir: demo/harness
    dotnet: dotnet
    target_framework: auto      # resolves to net8.0 for the bundled harness
report:
  language: ar                  # ar | en
  out_dir: runs
llm:
  enabled: true
  model: gpt-4o-mini
  token_env: OPENAI_API_KEY
  max_retries: 3
  fallback_label: needs-summary
```

| Section | Key settings |
|:--|:--|
| `github` | `repo`, `token_env` (`GITHUB_TOKEN`), `labels`, `dry_run`, `allow_live_issues`, `max_issues_per_run` |
| `analysis` | `max_depth`, `confidence_threshold`, `ignore` globs, `global_paths` |
| `selection` | `naming_convention`, optional `coverage_map` JSON file |
| `runner` | `kind`, `unity_path`, `platform`, `timeout_s`, `reruns`; under `shim`: `harness_dir`, `source_globs`, `dotnet`, `target_framework` |
| `llm` | `enabled`, `provider`, `base_url`, `model`, `token_env`, `max_retries`, `timeout_s`, `fallback_label` |

---

## Run artefacts

Each run lands in `<report.out_dir>/<timestamp>-<sha>/`:

| File | Contents |
|:--|:--|
| `plan.json` / `plan.md` | changed files, impact closure, selection, exclusions, gaps, fallback |
| `graph.json` | the full dependency graph (nodes + edges with weights) |
| `run.json` | runner used, per-test base/head results, classification, metrics |
| `report.md` | human-readable run report |
| `decisions.jsonl`, `audit.md` | the typed decision ledger and its rendered audit |
| `issues/` | issue drafts as JSON / Markdown |
| `results/` | raw NUnit3 XML from head, base and reruns |
| `logs/run.jsonl` | structured log with secrets redacted |

`runs/issue-registry.json` stores fingerprints of issues already opened so later runs can deduplicate.

---

## Testing and CI

### Automated tests (49)

| Test file | Tests | Covers |
|:--|:--:|:--|
| `tests/test_config.py` | 5 | defaults, YAML loading, validation errors |
| `tests/test_governance.py` | 7 | decision records, audit rendering, `PermissionGate`, issue cap |
| `tests/test_graph.py` | 4 | script graph edges, GUID links, weights |
| `tests/test_models.py` | 5 | data models and serialization |
| `tests/test_pipeline.py` | 2 | pipeline stages on a temporary repo |
| `tests/test_report.py` | 8 | fingerprints, LLM fallback, issue drafting and rendering |
| `tests/test_results.py` | 8 | NUnit3 XML parsing, regression / pre-existing / flaky classification |
| `tests/test_selection.py` | 5 | coverage linking, threshold, fallback, exclusions |
| `tests/test_unity_parsers.py` | 5 | `.meta` GUIDs, `.asmdef`, prefab/scene YAML, C# parsing |

```bash
python -m pytest tests -q            # 49 passed
python demo/scenarios/run_all.py     # ALL PASSED, 6 scenarios (needs dotnet)
```

### GitHub Actions

| Workflow | Trigger | Jobs |
|:--|:--|:--|
| [`.github/workflows/patchimpact.yml`](.github/workflows/patchimpact.yml) | push / PR to `main`, manual | **Python tests (49)** and **Demo scenarios S1–S6** through the dotnet shim; the job also fails if regenerating `demo/REPORT.md` produces a diff |
| [`.github/workflows/unity-full.yml`](.github/workflows/unity-full.yml) | nightly schedule, manual | **Check Unity secrets** preflight, then the full EditMode suite on Unity 2022.3.22f1 via `game-ci/unity-test-runner@v4` |

**What is and is not verified in hosted CI:**

- Every push runs the 49 Python tests and the complete six-scenario pipeline end to end. Nothing in that path needs a Unity licence.
- The nightly Unity suite is **skipped with a notice** while the repository has no `UNITY_LICENSE`, `UNITY_EMAIL` and `UNITY_PASSWORD` secrets; the preflight job checks for all three and the licensed job only runs when they exist. GameCI v4 activates the personal licence from those three values, so no separate activation-file step is needed.
- The `runner.kind: unity` path (driving a licensed Unity editor from PatchImpact itself) is therefore **not exercised by hosted CI in this repository**. It is meant for a machine or self-hosted runner with Unity 2022.3 installed and licensed; until that is set up, treat the shim path as the verified one.

To enable the nightly Unity suite, add three repository secrets (Settings → Secrets and variables → Actions): `UNITY_LICENSE` (the `.ulf` file contents), `UNITY_EMAIL`, `UNITY_PASSWORD`. Add `OPENAI_API_KEY` if you also want LLM narration instead of the template fallback.

---

## Project structure

```text
PatchImpact/
├── src/patchimpact/
│   ├── cli.py                  # plan | run | report | graph | metrics
│   ├── config.py               # patchimpact.yml schema + defaults
│   ├── pipeline.py             # orchestrates the six stages
│   ├── gitops.py               # isolated base/head worktrees
│   ├── governance.py           # decision records, audit ledger, PermissionGate
│   ├── models.py, storage.py, logging.py, errors.py
│   ├── unity/                  # C# parser, .meta GUID map, asmdef, prefab/scene YAML
│   ├── analysis/               # project index, script graph, impact closure, fallback
│   ├── selection/              # test discovery, coverage linking, selector
│   ├── runner/                 # UnityCliRunner, DotnetShimRunner, baseline runner
│   ├── results/                # NUnit3 parser, classifier
│   ├── report/                 # fingerprint, LLM narrator, rendering, issue drafting
│   └── github/                 # GitHub API client
├── tests/                      # 49 pytest tests
├── demo/
│   ├── unity-project/          # 27-test Unity 2D mini-game (scripts, prefabs, scene, asmdefs)
│   ├── harness/                # minimal NUnit shim (Program.cs + Shims/) compiled by the shim runner
│   ├── scenarios/run_all.py    # S1..S6 end-to-end runner + assertions
│   ├── site/                   # offline interactive demo site + build_data.py + data.js
│   ├── gen_meta.py             # deterministic .meta GUIDs = md5(asset path)
│   ├── REPORT.md               # demo results (regenerated by run_all.py)
│   ├── README.md               # demo project notes
│   ├── SUBMISSION.md           # hackathon submission text (Arabic)
│   └── RUNBOOK.html            # one-page on-screen runbook
├── docs/
│   ├── assets/banner.webp      # README banner
│   └── screenshots/            # real captures of the demo site views
├── .github/workflows/          # patchimpact.yml (CI) + unity-full.yml (licensed, gated)
├── patchimpact.example.yml     # annotated configuration
├── pyproject.toml
└── README.md
```

---

## Honest limitations

- **The verified runner is the shim.** It compiles only the pure-C# sources listed in `runner.shim.source_globs` (`Assets/Scripts/Core`, `Assets/Scripts/Gameplay`, `Assets/Tests/EditMode`); `MonoBehaviour` wrappers are excluded, and `[UnityTest]` coroutines and PlayMode are not executed. The Unity CLI runner exists (`runner.kind: unity`) and the nightly GameCI workflow is wired for it, but neither ran in hosted CI here without a Unity licence.
- **The demo is a miniature project.** 27 tests and 26 graph nodes prove the mechanism; they do not measure speed or accuracy on a large production codebase.
- **Static links are inferred, not proven.** Coverage links come from a direct-reference scan inside the test method, the naming convention, or an optional `coverage_map`. Runtime-only coupling (reflection, `SendMessage`, string-based lookups, ScriptableObject data flow) can create dependencies the graph does not see.
- **Closure depth is bounded.** `analysis.max_depth` defaults to 3; paths longer than that rely on the fallback rules rather than the graph.
- **Fallback favours safety over speed.** Any `.asmdef` or global change runs the full suite (S5: 0% reduction by design).
- **S2 checks reachability, not a failing test.** The prefab rename is followed through the GUID link to `PlayerHealthBehaviour.cs`, and the impact explanation for that node notes that the serialized `maximumHealth` field is no longer present in the script. The run lists that in the impact reasons only: `warnings` stays empty and no decision is escalated, because S2 produced no failing test.
- **Offline narration is a template.** Without `OPENAI_API_KEY` the issue body is deterministic Arabic prose labelled `needs-summary`, and the run is marked `degraded` (this is why the stored S1 demo run is `degraded`).
- **Issue dedup is fingerprint-based.** Issues created outside PatchImpact are not matched, and the local registry lives in `runs/issue-registry.json`.
- **Arabic-first output.** Selection reasons, narration and the demo report are written in Arabic; the UI (`demo/site`) is English.
- **No license file has been added yet.**

---

## Roadmap

- [x] C# / `.meta` / `.asmdef` / prefab / scene indexing
- [x] Reverse impact closure with edge-weighted confidence and fallback rules
- [x] Explainable test selection, exclusions and test-gap reporting
- [x] Dual runner: Unity CLI and dotnet shim
- [x] Base-vs-head classification with deterministic reruns
- [x] Typed decision ledger, `audit.md` and `PermissionGate`
- [x] LLM narration with deterministic Arabic template fallback
- [x] Fingerprint-based issue deduplication and issue cap
- [x] Six end-to-end demo scenarios, 49 unit tests, CI workflows, offline demo site
- [ ] Run the Unity CLI runner and the nightly GameCI suite on real Unity secrets
- [ ] PlayMode coverage and `[UnityTest]` support in the shim or a dedicated PlayMode runner
- [ ] Learn coverage links from runtime traces in addition to naming and `coverage_map`
- [ ] Optional English reason templates alongside the Arabic ones
- [ ] Add a license file and contributor guide

---

## Credits

- **Parsing:** [tree-sitter](https://tree-sitter.github.io/) and [tree-sitter-c-sharp](https://github.com/tree-sitter/tree-sitter-c-sharp)
- **Packaging / config / HTTP:** [PyYAML](https://pyyaml.org/), [requests](https://requests.readthedocs.io/)
- **Test format:** NUnit3 XML, as emitted by Unity Test Framework and by the bundled shim
- **CI for Unity:** [GameCI](https://game.ci/) (`game-ci/unity-test-runner@v4`) and [GitHub Actions](https://github.com/features/actions)
- **Demo site:** plain HTML, CSS and JavaScript — no frameworks, no external assets

---

## Author

**Zyad Khaled** — [@ZyadKhaled-ZK](https://github.com/ZyadKhaled-ZK)

If this project is useful to you or you find it interesting, consider leaving a star — it helps the repository reach more people.

<p align="center">
  <a href="https://github.com/ZyadKhaled-ZK/PatchImpact">
    <img src="https://img.shields.io/badge/%E2%AD%90%20Star-PatchImpact-d94f29?style=for-the-badge&logo=github&logoColor=white" alt="Star PatchImpact on GitHub">
  </a>
</p>

<sub>No license file has been added yet. If you would like to reuse the code, please open an issue first.</sub>
