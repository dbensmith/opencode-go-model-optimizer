# Architecture

The project is a small, consumer-agnostic engine with a CLI and a published JSON contract.
Nothing in the engine depends on OpenCode, Paseo or any particular agent runner.

## Design goals

- **One ranking method.** Paid tiers use Pareto analysis over Artificial Analysis benchmarks.
  There is no second method or allowance-based fallback.
- **Published-data classification.** Free, paid and dropped models are classified from
  published prices and allowances, never from naming conventions.
- **Explicit provenance.** Every output carries `generated_at`, `opencode_fetched_at` and
  `intelligence_fetched_at`, plus the snapshot and benchmark source.
- **No source data in the repository.** The repo ships code, tests and fixtures only.
- **Stable consumer contract.** `select`, `rank` and `diff` JSON are parsed by downstream
  consumers.

## Pipeline

```mermaid
flowchart LR
    I1["OpenCode API"] --> S["Normalizer and snapshot"]
    I2["OpenCode docs"] --> S
    I3["models.dev"] --> S
    I4["Console profiles"] --> S
    I5["Artificial Analysis"] -. "optional" .-> S
    S --> F["Eligibility and privacy filters"]
    F --> P["Pareto engine"]
    P --> O["CLI formatters"]
    P --> W["Actions summary and Docsify site"]
```

## Publishing pipeline

```mermaid
flowchart LR
    CI["Scheduled CI (run-optimizer.yml)"] --> FETCH["Ingest catalogue and AA benchmarks"]
    FETCH --> SELECT["Select every plan from one snapshot"]
    SELECT --> RENDER["scripts/render_optimizer_issue.py"]
    RENDER --> TIERS["README.md: per-plan tabs"]
    RENDER --> ANALYSIS["analysis.md: Pareto and catalogue"]
    RENDER --> DATA["data.md: all models"]
    RENDER --> ARTIFACT["Upload docs-site artifact"]
    ARTIFACT --> DOWNLOAD["publish-pages.yml: download artifact"]
    DOWNLOAD --> PAGES["Deploy to Docsify GitHub Pages"]
    SELECT --> JSON["select.json: all plans"]
    JSON --> ALIASES["plans/*.json aliases"]
    JSON --> PAGES
```

Every `Run Optimizer` run fetches one snapshot, selects `go`, `go-plus` and `go-teams`
from it, and renders the result once. `select.json` is the all-plan collection; the
`plans/*.json` files are extracted from the same payload. The generated `README.md` groups
each plan into a tab on the home page, while the Actions step summary keeps the single-plan
layout.

`Publish Pages` deploys the uploaded `docs-site` artifact only when `Run Optimizer` succeeds.
The optimizer also fails the run if `select.json` is missing a plan or the generated README is
missing its tab markup, so a broken build cannot replace the last good site.

## Module layout

Code lives in `src/opencode_go_model_optimizer/`, with one package per pipeline stage:

| Package or module | Responsibility |
| --- | --- |
| `ingest/` | Source fetchers (`catalogue`, `docs`, `console`, `models_dev`, `artificial_analysis`), shared types (`models`), HTTP helpers (`http`), and snapshot build/cache (`snapshot`) |
| `engine/` | Selection logic: `pareto`, `free_tier`, `pricing`, `criteria`, `tiers`, `diff` |
| `formatters/` | Renderers for `select`, `rank` and `diff`, plus shared `table` and `markdown` helpers; the package `__init__` is the public entry point |
| `cli_parser.py`, `cli.py` | Argument parsing, command dispatch and exit codes |
| `numbers.py`, `timestamps.py` | JSON-safe number handling and ISO 8601 provenance helpers |

Supporting code:

| Path | Responsibility |
| --- | --- |
| `scripts/` | CI rendering, Pareto checks, branch hygiene and console hydration verification |
| `docs/` | Docsify site source, including this guide and the generated data pages |
| `tests/` | Offline synthetic tests, live contract tests and browser verification |
| `.planning/PROJECT.md` | Living project goals, requirements and constraints |

## Public contract

The JSON from `select`, `rank` and `diff` is a public contract. Additive fields are safe.
Removing or renaming a key needs owner sign-off. `select.json` is the primary published
endpoint, alongside `rank.json`, `models.json`, `plans/*.json` and `snapshot.json`.

`select.json` is a versioned collection: `plans` is keyed by plan ID and every plan value has
the same schema. Adding a plan is additive; `plans/*.json` files are compatibility aliases
derived from the same run so per-plan and all-plan views cannot drift.

Internal flags and renderer details are not part of the contract.

## What is deliberately not here

- No consumer-specific profile generation or installation logic. Consumers read the published
  JSON.
- No committed upstream data. Fetch it live or pass a snapshot.
- No alternative ranking method when AA data is unavailable. The output is marked stale or the
  command fails.
- No hidden fallback that weakens privacy filters. Unknown retention fails closed when ZDR or a
  retention limit is requested.

## See also

- [How tiers are chosen](tier-selection.md)
- [Data sources, caching and stale data](data-sources.md)
- [Contributing](../../CONTRIBUTING.md)
