# OpenCode Go Model Optimizer

## What This Is

`opencode-go-model-optimizer` is a decoupled CLI engine that evaluates the active OpenCode Go catalogue—pricing, monthly allowances, privacy constraints, and Artificial Analysis benchmarks—and assigns models to the `heavy`, `balanced`, `light`, and `free` tiers without being bound to any consumer framework. Pareto analysis of benchmark quality against quota burn is the only ranking method for paid tiers; the `free` tier uses release recency.

Consumers read the published `select.json` on GitHub Pages instead of running the CLI. Humans audit runs through the Docsify README, analysis and data pages, the Actions step summary, and a single PR comment. When AA cannot be refreshed, all of these surfaces open with an "Intelligence rankings outdated" banner showing the cached data's timestamp, age and the fetch error.

## Core Value

Accurate Pareto tier selections at a stable public JSON endpoint, with transparent provenance and an honest warning whenever the intelligence behind the picks is stale.

## Current Milestone: v0.2 Control Plane & Ecosystem Signals

**Goal:** Harden the published JSON control plane with live-contract CI, capability and health metadata as orthogonal (non-scoring) signals, coding token-mix presets, and frozen v1 schemas — without touching Pareto-only ranking or the additive `schema_version: 1` contract.

**Target features:**
- Live contract tests on the scheduled optimizer workflow, with transient AA exit `4` handled neutrally and the last-good Pages deploy preserved
- Normalized model capabilities in snapshots, `models.json`, and `select.json`, with fail-closed `--require-vision` / `--require-tools` / `--require-reasoning` filters
- Orthogonal OpenCode status ingestion (`GET https://status.opencode.ai/api/status` — corrected from brief after live verification) as non-scoring `health` metadata, with opt-in `--exclude-outage` / `--exclude-degraded` filters and graceful degradation
- Coding token-mix presets (`--token-profile`) and `requests_per_week` alongside `requests_per_5h` / `requests_per_month`
- Published versioned JSON Schemas for `select.json`, `models.json`, and `free-matrix.json`, validated in CI
- Clean per-model ZDR fields in `free-matrix.json` and copy-paste `jq` consumer recipes in `docs/`

## Requirements

### Validated

- ✓ Evaluate OpenCode Go catalogue pricing and monthly allowances into `heavy`, `balanced`, `light`, and `free` tier selections
- ✓ Rank paid tiers with Pareto efficiency over Artificial Analysis benchmarks and quota burn; free tier by release recency
- ✓ `select`, `rank`, `diff`, and `fetch` CLI commands with JSON, table, env and GitHub Actions outputs
- ✓ Normalized timestamped snapshots, local snapshot caching, stale OpenCode snapshot recovery, and AA benchmark caching
- ✓ Privacy, region, training, zero-data-retention and retention-day filters
- ✓ Time-aware price multipliers, workload profiles, token mixes and quota-burn estimates
- ✓ Stale-if-error AA fetch: cache within TTL (`inf` accepts any age), live refresh otherwise, last cached benchmarks of any age on failure with `benchmark_source: "aa_stale"` and a loud stderr warning
- ✓ Key-less runs use cached benchmarks; with no cached benchmarks at all, ranking fails non-zero
- ✓ Transient AA outages (rate limits, 5xx, network) exit `4` as a neutral outcome; real failures exit `1`
- ✓ One Pareto-only optimizer pipeline per output in CI, with fixed-prefix AA cache keys (no `hashFiles`), cache-first PR runs with live fallback, live scheduled fetches, and no special CI flag
- ✓ PRs report a dedicated neutral Pareto check for exit `4`; on main an AA outage still fails the run
- ✓ Publish only on successful optimizer runs; a failed run keeps the last good Pages deploy
- ✓ A single `aa-failure` labelled issue is opened or updated while intelligence data is stale or absent, and closed with a comment when AA recovers
- ✓ Status, provenance timestamps and stale banner in the Actions step summary, PR comment and Docsify pages
- ✓ All-models table and `models.json` covering every catalogue model: selected, eligible but unselected with a reason, dropped with its exclusion reason, and an AA-ranking flag
- ✓ SVG Pareto-frontier, catalog-ranking and multi-plan comparison charts

### Active

- [ ] Run the live contract tests on the Run Optimizer schedule (v0.2)
- [ ] Normalized model capabilities (`vision`, `tool_calling`, `reasoning`, `structured_output`, `max_output`) in snapshots, `models.json`, and `select.json`, with fail-closed `--require-vision` / `--require-tools` / `--require-reasoning` filters (v0.2)
- [ ] Orthogonal OpenCode status ingestion as non-scoring `health` metadata, with `--exclude-outage` / `--exclude-degraded` filters (v0.2)
- [ ] Coding token-mix presets (`--token-profile`) and `requests_per_week` in `select.json` and `rank.json` (v0.2)
- [ ] Published versioned JSON Schemas (`select` / `models` / `free-matrix` v1) with CI contract tests (v0.2)
- [ ] Clean per-model ZDR fields in `free-matrix.json` and `jq` consumer recipes in `docs/` (v0.2)
- [ ] Code goals: modularity, DRY, and fewer lines of code without losing core functionality

### Out of Scope

- Consumer-specific integrations (profile file generation, consumer-side installs) — consumers read the published JSON endpoint.
- Withholding AA-derived data from publication — Pages publishes the full CLI JSON with AA metrics when available.
- A second ranking method or an allowance-based fallback — Pareto is the only method.

## Context

The CLI ingests the OpenCode API and docs, models.dev metadata and Artificial Analysis benchmarks into a normalized snapshot. Selection applies eligibility and privacy filters before Pareto ranking and renders CLI output; the same data feeds the Actions step summary, a single PR comment, Docsify pages with SVG/Mermaid charts, and raw JSON datasets. A separate monitor job watches benchmark health across scheduled runs and manages one GitHub issue. Offline tests use synthetic fixtures; live contract and browser verification are opt-in. Repository: `github.com/ogmodev/ogmo` (moved from `dbensmith/opencode-go-model-optimizer` on 2026-12-14, landed on main via PR #109; canonical published URLs are `https://ogmo.dev/ogmo/…`; the Python package, CLI name, and module path `opencode_go_model_optimizer` are unchanged).

## Constraints

- **Compatibility — JSON output is a public contract**: the CLI `--format json` output of `select`, `rank` and `diff` is parsed by downstream consumers. Additive fields are fine; removing or renaming keys needs owner sign-off. Internal renderer flags are not part of the contract; `select.json` is the primary published endpoint, alongside `rank.json`, `models.json`, `plans/*.json` and `snapshot.json`. `select.json` is an all-plan collection keyed by plan ID; `plans/*.json` are derived compatibility aliases.
- **Tech stack**: Python `>=3.15`, `uv`, `ruff`, and `pytest`, declared in `pyproject.toml` and used by the documented development workflow.
- **Privacy defaults**: Global-region models and training endpoints are excluded unless explicitly allowed; ZDR and retention filters fail closed when requested — selection must not silently weaken privacy criteria.
- **Stale intelligence is explicit**: cached benchmarks beyond their TTL are served with `aa_stale` metadata, a stderr warning and a published banner. The site never silently presents stale rankings as fresh.

## Key Decisions

| Decision | Rationale |
| --- | --- |
| Pareto over AA benchmarks is the only ranking method | one transparent, benchmark-backed ranking instead of competing methods |
| Stale-if-error for AA data | OpenCode data is the most important input; serve valid picks and label the intelligence as stale |
| Exit `4` for transient AA outages | a temporary AA problem is not a broken optimizer run on PRs, but still blocks publishing on main |
| Use cached benchmarks even without an AA key | a key-less run cannot fetch live, so a cache is still better than no ranking data |
| Fail only when no AA data exists at all | avoids mislabelled or benchmark-free paid picks |
| Publish only on successful runs | a failed optimizer run must not replace the last good site |
| One `aa-failure` issue with a dedicated label | a single tracked item for AA health, updated automatically and closed on recovery |
| Publish the status of every catalogue model | unselected and dropped models must be auditable, including those without AA ranking |
| One all-plan `select` collection, with per-plan aliases | plans are data, not routes; one snapshot gives consistent provenance and adding a plan stays additive |
| Keep the engine consumer-agnostic | consumers parse the published JSON contract |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-14 after starting milestone v0.2*
