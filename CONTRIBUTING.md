# Contributing

Thanks for improving `opencode-go-model-optimizer`. This guide covers local setup, tests,
module layout, branch hygiene and the publishing pipeline.

## Before you start

Read `.planning/PROJECT.md` in the repository. It is the living source of truth for goals,
requirements and constraints.

A few rules shape most changes:

- **JSON is a public contract.** The `--format json` output of `select`, `rank` and `diff` is
  parsed by downstream consumers. Additive fields are safe. Removing or renaming a key needs
  owner sign-off. `select.json` is an all-plan map keyed by plan ID; `plans/*.json` are derived
  aliases, so keep both generated from the same run.
- **Live data enters tests only as a renamed fixture.** `tests/fixtures/live_snapshot.json`
  is a renamed copy of a published snapshot (real prices, allowances, AA scores and request
  estimates under fictional model names; regenerate with `scripts/refresh_test_fixtures.py`).
  Other fixtures are synthetic. Do not commit raw catalogues, docs or benchmark snapshots.
- **Privacy defaults stay conservative.** Global-region models and training endpoints are
  blocked by default. ZDR and retention filters fail closed.
- **Stale intelligence is explicit.** Never present cached AA data as fresh. Keep the
  `aa_stale` marker, warning and published banner.

## Set up

Requires Python 3.15+ and `uv`.

```bash
git clone https://github.com/<owner>/opencode-go-model-optimizer.git
cd opencode-go-model-optimizer
uv sync
uv run opencode-go-model-optimizer --version
```

`uv sync` installs the runtime and development dependencies into `.venv`, including Playwright.

## Run checks

```bash
uv run pytest
uv run ruff check
uv run ruff format --check
```

The default `pytest` run is offline and uses only synthetic fixtures. It should pass without an
`AA_API_KEY` or network access.

## Run live contract tests

Live tests fetch the real sources and assert structural invariants only. They are skipped
unless you opt in:

```bash
OCGO_LIVE=1 uv run pytest tests/live -m live
```

They check that the docs privacy table parses, every active model is matched to
allowances/privacy/estimates, price multipliers are understood, and paid tiers are non-empty
when AA benchmark data is available.

## Verify the console scrape

The Go console table is rendered client-side. The served HTML contains stale build-time
numbers, rows stay hidden until revealed, and visible cells count up through an animation.
Only rendered rows are comparable, never raw HTML.

`scripts/verify_console_hydration.py` drives a real headless browser to the console's `#limits`
anchor, which renders every model row directly. It reads the final values from the rendered
rows' `sr-only` spans and asserts that our computed estimates (Go API allowances plus scraped
bundle profiles) equal every rendered row on both plans. Coverage is exhaustive: a subset-only
run is a failure, not a pass. If the anchor stops revealing all rows, the script falls back to a
count-agnostic `VIEW ALL` click.

```bash
# One-time browser install
uv run playwright install --with-deps chromium

# Run the verifier
uv run python scripts/verify_console_hydration.py

# Or through pytest
OCGO_BROWSER=1 uv run pytest tests/live -m browser
```

By default the verifier also waits for the count-up animation to settle and fails loudly if the
visible cells disagree with the `sr-only` values. Pass `--fast` to skip that guard.

On Linux, if Chromium cannot launch because host libraries such as `libasound` are missing, the
verifier runs the equivalent install command through the active Python interpreter once. If
that fails, it prints the exact command to run manually.

## Module layout

| Package or module | Responsibility |
| --- | --- |
| `src/opencode_go_model_optimizer/ingest/` | Source fetchers, shared model types, HTTP helpers and snapshot caching |
| `src/opencode_go_model_optimizer/engine/` | Pareto ranking, free tier, pricing, criteria, tier allocation and diffing |
| `src/opencode_go_model_optimizer/formatters/` | Output renderers for `select`, `rank` and `diff` |
| `src/opencode_go_model_optimizer/cli_parser.py` | Argument definitions and validators |
| `src/opencode_go_model_optimizer/cli.py` | Command dispatch and exit codes |
| `scripts/` | CI rendering, Pareto checks, branch hygiene and browser verification |
| `docs/` | Docsify site source and generated data pages |
| `tests/` | Offline tests, live contract tests and browser tests |

See [Architecture](#architecture) below for the pipeline and public-contract notes.

## Architecture

The project is a small, consumer-agnostic engine with a CLI and a published JSON contract.
Nothing in the engine depends on OpenCode, Paseo or any particular agent runner.

### Design goals

- **One ranking method.** Paid tiers use Pareto analysis over Artificial Analysis benchmarks.
  There is no second method or allowance-based fallback.
- **Published-data classification.** Free, paid and dropped models are classified from published
  prices and allowances, never from naming conventions.
- **Explicit provenance.** Every output carries `generated_at`, `opencode_fetched_at` and
  `intelligence_fetched_at`, plus the snapshot and benchmark source.
- **No source data in the repository.** The repo ships code, tests and fixtures only.
- **Stable consumer contract.** `select`, `rank` and `diff` JSON are parsed by downstream
  consumers.

### Pipeline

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

### Publishing pipeline

```mermaid
flowchart LR
    CI["Scheduled CI (run-optimizer.yml)"] --> FETCH["Ingest catalogue and AA benchmarks"]
    FETCH --> SELECT["Select every plan from one snapshot"]
    SELECT --> RENDER["scripts/render_optimizer_issue.py"]
    RENDER --> ANALYSIS["analysis.md: Pareto and catalogue"]
    RENDER --> DATA["data.md: all models"]
    RENDER --> ARTIFACT["Upload docs-site artifact"]
    ARTIFACT --> DOWNLOAD["publish-pages.yml: download artifact"]
    DOWNLOAD --> PAGES["Deploy to Docsify GitHub Pages"]
    SELECT --> JSON["select.json: all plans"]
    JSON --> ALIASES["plans/*.json aliases"]
    JSON --> HOME["_home.md: picks card and run metadata"]
    JSON --> PAGES
```

Every `Run Optimizer` run fetches one snapshot, selects `go`, `go-plus` and `go-teams` from it,
and renders the result once. `select.json` is the all-plan collection; the `plans/*.json` files are
extracted from the same payload. The home page renders the per-plan picks card and run metadata
from `select.json` in the browser, while the Actions step summary keeps the single-plan layout.

`Publish Pages` deploys the uploaded `docs-site` artifact only when `Run Optimizer` succeeds. The
optimizer also fails the run if `select.json` is missing a plan, so a broken build cannot replace
the last good site.

### Public contract

The JSON from `select`, `rank` and `diff` is a public contract. Additive fields are safe.
Removing or renaming a key needs owner sign-off. `select.json` is the primary published endpoint,
alongside `rank.json`, `models.json`, `plans/*.json` and `snapshot.json`.

`select.json` is a versioned collection: `plans` is keyed by plan ID and every plan value has the
same schema. Adding a plan is additive; `plans/*.json` files are compatibility aliases derived from
the same run so per-plan and all-plan views cannot drift. Internal flags and renderer details are
not part of the contract.

### What is deliberately not here

- No consumer-specific profile generation or installation logic. Consumers read the published
  JSON.
- No committed upstream data beyond the renamed live test fixture
  (`tests/fixtures/live_snapshot.json`). Fetch live data or pass a snapshot.
- No alternative ranking method when AA data is unavailable. The output is marked stale or the
  command fails.
- No hidden fallback that weakens privacy filters. Unknown retention fails closed when ZDR or a
  retention limit is requested.

## Branch hygiene

`scripts/prune-branches.sh` fetches and prunes `origin`, fast-forwards local `main` (including
when checked out), removes only branches merged into `origin/main` (including `[gone]`
branches) that are not checked out in any worktree, and removes remote-tracking refs for
unconfigured remotes.

Branches with an upstream are pruned once merged. Branches that were never pushed are pruned
only after 24 hours of inactivity (`PRUNE_BRANCH_GRACE_SECONDS` overrides, `0` disables the
delay), so agents can create branches freely. It preserves unmerged local-only branches and
`refs/paseo/*`.

The script runs from `paseo.json` during worktree setup and teardown. Preview changes with:

```bash
bash scripts/prune-branches.sh --dry-run
```

Paseo's new-workspace base defaults to the branch checked out in the main checkout. Keep the
main checkout on `main`, and pass an explicit `origin/main` base otherwise.

## CI and publishing

| Workflow | Purpose |
| --- | --- |
| `ci.yml` | Offline tests, lint and the reusable CI checks |
| `pr-ci.yml` | Pull-request CI, including a cache-first optimizer output comment and a neutral Pareto check for exit `4` |
| `run-optimizer.yml` | Scheduled and push runs: fetch, select, render the site, upload the `docs-site` artifact, monitor AA health |
| `publish-pages.yml` | Deploy the last successful `docs-site` artifact to GitHub Pages |

The optimizer loads `AA_API_KEY` from 1Password with a service account. Do not commit secrets.
The AA benchmark and cooldown caches use fixed prefixes (`aa-benchmarks-v2-`, `aa-ratelimit-v1-`)
so source edits do not invalidate restores. A failed optimizer run never replaces the last good
Pages deploy. A single `aa-failure` issue tracks stale or absent AA data and is closed when AA
recovers.

The published `select.json` is `select --format json --explain --top-n 3`. The site also
publishes `rank.json`, `models.json`, `plans/*.json`, `snapshot.json`, `free-matrix.json`, the
analysis and data pages, and SVG charts.

## Commit and pull-request conventions

- **Branches:** Conventional Branch format `<type>/<short-kebab-desc>`, where type is `feat`,
  `fix`, `docs` or `chore`.
- **Commits:** Conventional Commits with a lowercase scope, for example
  `docs(readme): rewrite the getting-started path`.
- **Pull requests:** the title mirrors the commit subject. Include a **Testing** section that
  says what you ran.

Run `uv run pytest` and `uv run ruff check` before opening a pull request. If you changed the
console scrape or live ingest, say whether you ran the live or browser checks.

## License

By contributing, you agree that your contributions are licensed under the MIT License. See
[LICENSE](LICENSE).
