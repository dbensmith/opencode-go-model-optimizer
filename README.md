# OpenCode Go Model Optimizer

`opencode-go-model-optimizer` turns the live OpenCode Go catalogue into four model picks:
`heavy`, `balanced`, `light`, and `free`.

Paid picks are Pareto-efficient. The CLI compares Artificial Analysis benchmark quality with
the monthly quota each model burns, keeps only the Pareto frontier, and chooses the best value
in each capability band. The free tier is chosen from published zero-cost models by release
recency. Published JSON carries provenance timestamps, and stale benchmark data is labelled
rather than hidden.

## Consumer quick start: use the published picks

The quickest way to use the optimizer is to read the picks that CI already produced. Run
Optimizer refreshes them every eight hours (07:00, 15:00 and 23:00 UTC) and publishes a
machine-readable payload to GitHub Pages:

- **Latest picks:** <https://dbensmith.github.io/opencode-go-model-optimizer/>
- **Consumer JSON:** <https://dbensmith.github.io/opencode-go-model-optimizer/select.json>

The site's home page groups the latest picks into one tab per plan, so you can switch between
`go`, `go-plus` and `go-teams` without reading the others. `select.json` is the
machine-readable collection with every plan.

```bash
# All plans in one response, keyed by plan ID
curl -s https://dbensmith.github.io/opencode-go-model-optimizer/select.json \
  | jq '.plans | with_entries(.value = .value.tiers)'

# One plan's picks
curl -s https://dbensmith.github.io/opencode-go-model-optimizer/select.json \
  | jq '.plans["go-plus"].tiers'
```

`select.json` is the public contract for consumers such as OpenCode, Paseo profile tooling,
or your own scripts. It is one document containing every plan:

| Field | Meaning |
| --- | --- |
| `schema_version` | Version of the all-plan collection envelope (`1`) |
| `plans` | Object keyed by plan ID: `go`, `go-plus`, `go-teams`; each value has the same schema as `select --plan` |
| `plans.<plan>.tiers` | Model ID for each tier: `heavy`, `balanced`, `light`, `free` |
| `plans.<plan>.names` | Display name for each tier's pick; empty when the catalogue has no name |
| `plans.<plan>.fallbacks` | Ordered candidates per tier when the publisher used `--top-n`; the primary pick is first |
| `snapshot.source` | Where the catalogue came from: `live`, `cache`, `stale-cache`, or `file` |
| `snapshot.benchmark_source` | Where the benchmark data came from: `aa_live`, `aa_cache`, `aa_stale`, or `none` |
| `settings` | Effective filters, profile, price basis and burn basis for the run |
| `generated_at` | When the picks were computed (ISO 8601 UTC) |
| `opencode_fetched_at` | When the OpenCode catalogue and docs were fetched |
| `intelligence_fetched_at` | When the Artificial Analysis data was fetched; `null` when unavailable |

The top-level `plan`, `tiers`, `names`, `fallbacks`, `explanations` and `excluded` fields mirror
the primary plan (`go` for the default snapshot) so older single-plan consumers keep working.
New consumers should read `plans`; plan keys are additive, so ignore any key you do not know.
The published payload also includes `explanations` and `excluded` because CI runs
`select --explain`. If `benchmark_source` is `aa_stale`, the picks still work, but the
intelligence behind them is old: the site shows a stale-intelligence banner and the CLI prints
a warning. With no benchmark data at all, paid ranking fails instead of silently using another
method.

The same site publishes `rank.json`, `models.json`, the per-plan `plans/*.json` aliases,
`snapshot.json`, `free-matrix.json`, the analysis and data pages, and SVG charts. See
[Consume the published JSON](docs/how-to/consume-published-json.md) for field-level details.

## Run it yourself

Requires **Python 3.15+**.

```bash
pipx install opencode-go-model-optimizer
export AA_API_KEY="your-free-artificial-analysis-key"
opencode-go-model-optimizer select
```

Or run it ephemerally with `uvx`:

```bash
uvx opencode-go-model-optimizer select --format table
```

Paid ranking needs Artificial Analysis benchmarks. Put a free AA key in `AA_API_KEY`; the key
stays on your machine and only your runs use it. Without a key, the CLI uses cached benchmarks
when available; data outside the cache TTL is marked `aa_stale`. If no cached data exists,
`select`, `rank` and `diff` fail: exit `1` for a real failure, exit `4` for a transient AA
outage. The free tier's ranking does not use AA data, but `select` still needs AA data for the
paid tiers.

The default `select` format is `json`. Use `--format table` for a human-readable pick list:

```bash
opencode-go-model-optimizer select --format table
```

## What the tiers mean

| Tier | Best for | How it is chosen |
| --- | --- | --- |
| `heavy` | Complex reasoning and high-stakes work | Best value on the Pareto frontier among models with at least 90% of the best frontier quality |
| `balanced` | Cost-effective daily work | Best value on the Pareto frontier among models with at least 60% of the best frontier quality |
| `light` | High-throughput, low-latency work | Lowest quota burn on the Pareto frontier |
| `free` | Zero-cost experimentation and fallback | Newest eligible zero-price model, then largest context, then model ID |

Tiers may share a model. The allocator fills `heavy`, `balanced` and `light` in order and
prefers unused models, so a tier moves to its next candidate before duplicating an earlier
pick. Tiers share only when no unused candidate remains; the optimizer does not manufacture a
distinct but dominated pick.

## How models are chosen

```mermaid
flowchart LR
    A["OpenCode catalogue, docs and models.dev"] --> C["Normalized snapshot"]
    B["Artificial Analysis benchmarks"] --> C
    C --> D["Published-data classification and privacy filters"]
    D --> E["Pareto frontier: quality vs quota burn"]
    E --> F["heavy / balanced / light"]
    D --> G["free by release recency"]
```

1. **Ingest.** Fetch the OpenCode Go catalogue, the Go docs privacy and allowance data,
   models.dev metadata, the console request profiles, and Artificial Analysis benchmarks.
2. **Classify and filter.** Free, paid and dropped models are classified from published
   prices and allowances only. Status, model type, price and allowance checks run before
   privacy filters. Global-region models and endpoints that train are blocked by default.
3. **Score.** Quality blends the AA Intelligence Index with the AA Engineering index using
   the active workload profile. Quota burn is the percentage of the plan's monthly allowance
   consumed per 1,000 turns.
4. **Pick.** Dominated models are removed. `heavy`, `balanced` and `light` are the best
   quality-per-burn values in their bands. `free` is the newest eligible zero-price model.

Paid tiers use AA benchmarks and nothing else. There is no second ranking method or
allowance-based fallback. Read [How tiers are chosen](docs/explanation/tier-selection.md) for
the full algorithm, profiles, tie-breakers and a worked example.

## Commands

### `select`

Selects one model per tier for every OpenCode plan. The default format is `json`; omit
`--plan` to select `go`, `go-plus` and `go-teams` from the same snapshot.

```bash
opencode-go-model-optimizer select
opencode-go-model-optimizer select --format table
opencode-go-model-optimizer select --plan go
opencode-go-model-optimizer select --explain --format json
```

| Format | Output |
| --- | --- |
| `json` | All-plan collection with `schema_version` and a `plans` map; each plan has `tiers`, `names`, `snapshot`, `settings` and timestamps |
| `table` | One table with a Plan column; `--explain` adds metrics |
| `compact` | `<plan> <tier> <model_id> <name>` lines |
| `env` | Plan-scoped shell variables such as `OPENCODE_MODEL_GO_HEAVY` and `OPENCODE_MODEL_GO_PLUS_HEAVY_NAME` |
| `github-output` | Plan-scoped output lines such as `go_heavy=` and `go_plus_heavy_name=` |

Passing `--plan <id>` returns the original single-plan payload. Its fields are also copied to
the top level of the all-plan document under the snapshot's primary plan (`go` by default), so
existing consumers keep working.

Example all-plan JSON shape (model IDs and names are illustrative):

```json
{
  "schema_version": 1,
  "plan": "go",
  "tiers": {
    "heavy": "opencode-go/model-a",
    "balanced": "opencode-go/model-b",
    "light": "opencode-go/model-c",
    "free": "opencode-go/model-d"
  },
  "snapshot": {
    "source": "live",
    "benchmark_source": "aa_live"
  },
  "settings": {
    "profile": "general",
    "price_basis": "blended",
    "burn_basis": "auto"
  },
  "generated_at": "YYYY-MM-DDTHH:MM:SSZ",
  "opencode_fetched_at": "YYYY-MM-DDTHH:MM:SSZ",
  "intelligence_fetched_at": "YYYY-MM-DDTHH:MM:SSZ",
  "plans": {
    "go": {
      "plan": "go",
      "tiers": {"heavy": "opencode-go/model-a", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"},
      "names": {"heavy": "Model A", "balanced": "Model B", "light": "Model C", "free": "Model D"}
    },
    "go-plus": {
      "plan": "go-plus",
      "tiers": {"heavy": "opencode-go/model-e", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"},
      "names": {"heavy": "Model E", "balanced": "Model B", "light": "Model C", "free": "Model D"}
    },
    "go-teams": {
      "plan": "go-teams",
      "tiers": {"heavy": "opencode-go/model-f", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"},
      "names": {"heavy": "Model F", "balanced": "Model B", "light": "Model C", "free": "Model D"}
    }
  }
}
```

`--top-n N` adds ordered `fallbacks` per tier. `--explain` adds per-tier metrics and
rationale, plus each plan's `excluded` list of dropped models and reasons.

### `rank`

Ranks every active model by Pareto metrics. The default format is `table`; `json` returns an
object with provenance timestamps and a `models` array.

```bash
opencode-go-model-optimizer rank
opencode-go-model-optimizer rank --format json
```

The table includes Rank, Model ID, Tier, BPE, IQ, Burn %, Allowance, Output Cost and Release.
Optional `Req/month`, `Privacy` and `Price x` columns appear when the data is available.

### `diff`

Compares catalogue, pricing, status, capability and benchmark, privacy, and tier assignments
between two snapshots.

```bash
opencode-go-model-optimizer fetch --out previous.json
# ...later...
opencode-go-model-optimizer fetch --out current.json
opencode-go-model-optimizer diff --old previous.json --new current.json
```

`--old` is required. `--new` defaults to a live fetch, then your local cache.
`--fail-on-change` exits `2` when anything changed, which is useful in scheduled CI jobs.
Use `--format json` for machine-readable drift reports.

### `fetch`

Captures a normalized, timestamped snapshot:

```bash
opencode-go-model-optimizer fetch --out snapshot.json
```

Ingest problems such as a missing per-plan allowance, an unpublished price, unreachable
console profiles or an AA key that returned no benchmarks are stored in the snapshot's
`warnings` list and printed to stderr. They do not fail the fetch.

## Options

`--version` prints `opencode-go-model-optimizer <version>`.

### Plan, input and output

| Option | Default | Applies to | Description |
| --- | --- | --- | --- |
| `--plan {go,go-plus,go-teams}` | all plans (`select`), `go` (others) | all commands | Plan whose monthly allowances are used; omit on `select` for every plan |
| `--snapshot <file>` | none | `select`, `rank` | Read a local snapshot and make no network calls |
| `--cache-ttl <seconds>` | `0` or `OPENCODE_GO_CACHE_TTL` | `select`, `rank`, `diff` | Reuse a cached snapshot for this many seconds |
| `--aa-cache-ttl <seconds>` | `86400` or `OPENCODE_GO_AA_CACHE_TTL` | all commands | AA benchmark cache TTL; `0` skips the cache read and fetches live when a key is set; `OPENCODE_GO_AA_CACHE_TTL=inf` accepts any age |
| `-o, --output <file>` | stdout | `select`, `rank`, `diff` | Write output to a file |
| `--out <file>` | `snapshot.json` | `fetch` | Snapshot destination |

### Ranking and pricing

These options apply to `select` and `rank`. `diff` also accepts `--profile`.

| Option | Default | Description |
| --- | --- | --- |
| `--profile {general,coding,reasoning,fast}` | `general` | Workload profile for token mix and benchmark weights |
| `--weights <iq,coding>` | profile weights | Override the AA Intelligence and Engineering weights |
| `--tokens <in,cache,out>` | profile mix | Override the per-turn token mix |
| `--burn-basis {auto,tokens,estimate}` | `auto` | Source of quota burn: `estimate` uses console request estimates; `tokens` uses the synthetic mix; `auto` picks `estimate` unless `--tokens` or a non-`general` profile is set |
| `--price-basis {now,blended,worst,list}` | `blended` | Apply conditional price multipliers as of `--at`; `blended` is the 7-day time-weighted average, `worst` the 7-day maximum, `list` ignores multipliers |
| `--at <ISO8601>` | now | Reference time for `--price-basis` |
| `--max-burn <pct>` | none | Maximum monthly quota burn per 1,000 turns |
| `--max-output-cost <usd>` | none | Maximum output price per 1M tokens |

### Filters and privacy

These options apply to `select` and `rank`.

| Option | Default | Description |
| --- | --- | --- |
| `--skip <model_id>` | none | Exclude a model; repeatable |
| `--min-context <tokens>` | `0` | Minimum context window |
| `--min-output <tokens>` | `0` | Minimum output token limit |
| `--allow-global-region` | off | Allow models whose docs require the Global workspace region |
| `--allow-paid-training` | off | Allow paid endpoints that train on request data |
| `--allow-free-training` | off | Allow free endpoints that train on request data |
| `--require-zdr` | off | Only allow zero-data-retention models; unknown retention fails |
| `--max-retention-days <N>` | none | Exclude models retaining data longer than N days; unknown retention fails |

Privacy filters apply to every tier, including `free`, and to `--prefer` pins. A pinned model
that fails them is ignored with a warning. Models without privacy data pass unless
`--require-zdr` or `--max-retention-days` is set. The API's `limited_regions` flag is advisory
regional availability, not the workspace Global setting, so it does not block on its own.

### Selection and command-specific options

| Option | Default | Applies to | Description |
| --- | --- | --- | --- |
| `--prefer <tier>=<model_id>` | none | `select` | Pin a model to a tier; repeatable |
| `--top-n <count>` | `1` | `select` | Number of ordered candidates per tier; adds `fallbacks` when greater than 1 |
| `--explain` | off | `select` | Add per-tier metrics, rationale and the `excluded` list |
| `--strict` | off | `select` | Write output, then exit `3` if any tier is empty |
| `--format <name>` | command-specific | `select`, `rank`, `diff` | `select`: `json` (default), `table`, `compact`, `env`, `github-output`; `rank` and `diff`: `table` (default), `json` |
| `--old <file>` | required | `diff` | Old snapshot |
| `--new <file>` | live fetch, then cache | `diff` | New snapshot |
| `--fail-on-change` | off | `diff` | Exit `2` when anything changed |

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Runtime error, including a bad key or no AA benchmark data at all |
| `2` | Usage error, or `diff --fail-on-change` detected changes |
| `3` | `select --strict` found an empty tier |
| `4` | Pareto unavailable because of a transient AA failure (rate limit, local cooldown, 429, AA 5xx, network error or timeout) |
| `130` | Interrupted |

Exit `4` applies to `select`, `rank` and `diff` and is a neutral outcome for CI. Any AA failure
that is not transient, such as a 401, 403, or an unset key with no cached data, exits `1`.

## API keys, caching and offline use

- `AA_API_KEY` is the only required key. Get a free key from Artificial Analysis. Without a
  key or after a failed live fetch, the CLI uses cached benchmarks. A cache within its TTL is
  reported as `aa_cache`; older cached data is `aa_stale`.
- The snapshot cache lives under `$XDG_CACHE_HOME/opencode-go-model-optimizer`
  (default `~/.cache/opencode-go-model-optimizer`). It contains `snapshot-<plan>.json`,
  `aa-benchmarks.json` and `aa-ratelimit.json`.
- `--snapshot <file>` makes `select` and `rank` fully offline. Create the file with
  `fetch --out`.
- `--cache-ttl` and `OPENCODE_GO_CACHE_TTL` control how long a local snapshot is reused.
  `--aa-cache-ttl` and `OPENCODE_GO_AA_CACHE_TTL` do the same for AA benchmarks. Set
  `OPENCODE_GO_AA_CACHE_TTL=inf` to accept a cache of any age; a miss still fetches live.
- When a live fetch fails, the CLI falls back to the local cache and prints a warning with
  the cache's fetch time and age. If there is no cache, it fails with an error suggesting
  `--snapshot` or `fetch`.

When you display AA-derived values, attribute them: "Source: Artificial Analysis
(artificialanalysis.ai)."

## Data policy

- **No upstream data is stored in this repository.** The repo ships no model catalogue,
  docs, pricing or benchmark snapshots. Tests use synthetic fixtures with fictional models.
- **Caches are consumer-maintained.** The CLI writes only to your local cache directory.
  Nothing is bundled or pre-populated.
- **Fetch it yourself.** `fetch --out snapshot.json` keeps a snapshot on your machine.
- **Published results include AA-derived selections.** Run Optimizer publishes the CLI's JSON
  output to GitHub Pages, including AA-derived metrics when available. Artificial Analysis
  benchmarks are never committed to the repository.

## Documentation

The README covers the quickest paths and the full command and flag reference. Deeper guides
live in `docs/` and are also published on the site:

**How-to guides**

- [Consume the published JSON](docs/how-to/consume-published-json.md)
- [Choose models for a workload](docs/how-to/choose-models-for-a-workload.md)
- [Enforce privacy constraints](docs/how-to/enforce-privacy.md)
- [Run offline or from a saved snapshot](docs/how-to/run-offline.md)
- [Automate tier selection in CI](docs/how-to/automate-in-ci.md)
- [Diff two snapshots](docs/how-to/diff-snapshots.md)

**Reference**

- [Output formats and JSON contract](docs/reference/outputs.md)

**Explanation**

- [How tiers are chosen](docs/explanation/tier-selection.md)
- [Data sources, caching and stale data](docs/explanation/data-sources.md)
- [Architecture](docs/explanation/architecture.md)

## Development

Requires Python 3.15+ and `uv`.

```bash
git clone https://github.com/<owner>/opencode-go-model-optimizer.git
cd opencode-go-model-optimizer
uv sync
uv run pytest
uv run ruff check
```

The default test run is offline and uses synthetic fixtures. Live contract tests and the
headless-browser console verification are opt-in. See [CONTRIBUTING.md](CONTRIBUTING.md) for
setup, test, module-layout, branch-hygiene and publishing details.

## License

MIT License. See [LICENSE](LICENSE).
