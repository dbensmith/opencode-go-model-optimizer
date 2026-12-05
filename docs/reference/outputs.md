# Output formats and JSON contract

Every query command (`select`, `rank` and `diff`) writes to stdout by default. Use
`-o/--output <file>` for those commands. `fetch` writes the snapshot to `--out <file>` and
prints its status to stderr.

## `select` formats

### `json`

The default. The payload contains:

| Field | Type | Present | Meaning |
| --- | --- | --- | --- |
| `plan` | string | always | Active plan: `go`, `go-plus` or `go-teams` |
| `tiers` | object | always | Tier name to full model ID; a tier can be an empty string |
| `names` | object | always | Tier name to display name, or an empty string |
| `fallbacks` | object | when `--top-n > 1` | Tier name to ordered model IDs; the primary pick is first |
| `snapshot` | object | always | Snapshot provenance; see below |
| `settings` | object | always | Effective run criteria; see below |
| `generated_at` | string | always | When the picks were computed |
| `opencode_fetched_at` | string or null | always | When the catalogue and docs were fetched |
| `intelligence_fetched_at` | string or null | always | When the AA data was fetched |
| `explanations` | object | with `--explain` | Tier name to per-tier metrics |
| `excluded` | array | with `--explain` | Dropped models and reasons |

Example:

```json
{
  "plan": "go",
  "tiers": {
    "heavy": "opencode-go/model-a",
    "balanced": "opencode-go/model-b",
    "light": "opencode-go/model-c",
    "free": "opencode-go/model-d"
  },
  "names": {
    "heavy": "Model A",
    "balanced": "Model B",
    "light": "Model C",
    "free": "Model D"
  },
  "snapshot": {
    "source": "live",
    "benchmark_source": "aa_live"
  },
  "settings": {
    "top_n": 1,
    "profile": "general",
    "price_basis": "blended",
    "burn_basis": "auto",
    "allow_global_region": false,
    "allow_paid_training": false,
    "allow_free_training": false,
    "max_retention_days": null,
    "require_zdr": false,
    "min_context": 0,
    "min_output": 0,
    "max_output_cost": null,
    "max_burn": null,
    "skip": [],
    "prefer": {},
    "tokens": null,
    "weights": null,
    "at": "YYYY-MM-DDTHH:MM:SSZ"
  },
  "generated_at": "YYYY-MM-DDTHH:MM:SSZ",
  "opencode_fetched_at": "YYYY-MM-DDTHH:MM:SSZ",
  "intelligence_fetched_at": "YYYY-MM-DDTHH:MM:SSZ"
}
```

#### `snapshot`

| Field | Meaning |
| --- | --- |
| `source` | `live`, `cache`, `stale-cache` or `file` |
| `benchmark_source` | `aa_live`, `aa_cache`, `aa_stale` or `none` |
| `benchmark_error` | The AA failure reason, when present |
| `benchmark_stats` | Request count, cache age, cooldown and remaining quota telemetry |

A stale fallback sets `benchmark_source: "aa_stale"` and prints a warning to stderr. A run with
no AA data at all still produces this block with `benchmark_source: "none"`, but paid ranking
fails before a `select` payload can be written.

#### `settings`

`settings` records the effective criteria, not just the flags you passed. Defaults are
resolved, so a consumer can compare runs without knowing the CLI defaults.

| Field | Meaning |
| --- | --- |
| `top_n` | Requested candidates per tier |
| `profile`, `price_basis`, `burn_basis` | Effective ranking modes |
| `allow_global_region`, `allow_paid_training`, `allow_free_training` | Privacy opt-ins |
| `max_retention_days`, `require_zdr` | Retention filters |
| `min_context`, `min_output`, `max_output_cost`, `max_burn` | User limits |
| `skip` | Sorted skipped model IDs |
| `prefer` | Tier-to-model pins |
| `tokens`, `weights` | Explicit overrides, or `null` |
| `at` | Reference time used for price multipliers |

#### `explanations`

Keyed by tier. Each entry includes:

| Field | Meaning |
| --- | --- |
| `model_id`, `name` | Selected model and display name |
| `monthly_allowance` | Allowance for the active plan, or `"unlimited"` |
| `output_cost_per_1m` | Output price in USD per 1M tokens |
| `turn_cost_usd` | Cost of one standardized turn |
| `quota_burn_pct` | Percentage of the monthly allowance per 1,000 turns |
| `aa_iq`, `aa_coding`, `speed_tps` | Artificial Analysis metrics, when available |
| `bpe` | Bidirectional Pareto Efficiency; `1.000` for frontier models |
| `is_pareto` | Whether the model is on the frontier |
| `context` | Context window |
| `requests_per_5h`, `requests_per_month` | Console request estimates, when available |
| `burn_basis_used` | `estimate` or `tokens` after `auto` resolution |
| `privacy` | Privacy record, when available |
| `price_multiplier`, `next_price_change` | Effective multiplier and upcoming change, when present |

#### `excluded`

An array of objects:

```json
[
  {
    "model_id": "opencode-go/model-x",
    "reasons": ["no published allowance for plan go"]
  }
]
```

Reasons come from published-data classification, privacy filters, or the absence of AA
benchmarks for a paid tier.

### `table`

Base columns: `Tier`, `Model ID`, `Model Name`, `Allowance (<plan>)`, `Output Cost`, `Context`.
With `--explain`, adds `IQ`, `BPE`, `Burn %`, `Turn Cost`, and `Price x` when any selected
model has a multiplier.

### `compact`

One line per non-empty tier:

```text
heavy opencode-go/model-a Model A
balanced opencode-go/model-b Model B
```

The display name is omitted when the catalogue has no name.

### `env`

Shell assignments. The block includes:

```text
OPENCODE_MODEL_GENERATED_AT="..."
OPENCODE_MODEL_OPENCODE_FETCHED_AT="..."
OPENCODE_MODEL_INTELLIGENCE_FETCHED_AT="..."
OPENCODE_MODEL_HEAVY="opencode-go/model-a"
OPENCODE_MODEL_HEAVY_NAME="Model A"
```

`OPENCODE_MODEL_<TIER>_FALLBACKS` is added when `--top-n` is greater than 1.

### `github-output`

`$GITHUB_OUTPUT` lines. The block includes `generated_at`, `opencode_fetched_at`,
`intelligence_fetched_at`, `<tier>`, `<tier>_name`, and `<tier>_fallbacks` when applicable.

## `rank` formats

### `table`

The default. Base columns: `Rank`, `Model ID`, `Tier`, `BPE`, `IQ`, `Burn %`, `Allowance`,
`Output Cost`, `Release`. Optional columns appear when the data exists:

| Column | Present when |
| --- | --- |
| `Req/month` | Any model has a request estimate |
| `Privacy` | Any model has privacy metadata |
| `Price x` | Any model has a price multiplier |

### `json`

An object with the three provenance timestamps and a `models` array. Each model includes its
catalogue fields plus the ranking fields `rank`, `tier`, `bpe`, `is_pareto`,
`composite_burn_pct` and `effective_quality`. `requests_per_month` and `price_multiplier` are
added when available. Empty `canonical_id`, `multipliers` and `request_estimates` fields are
omitted.

## `diff` formats

### `table`

A provenance header followed by sections for added models, removed models, status changes,
pricing and allowance changes, capability and benchmark changes, privacy and region changes,
and tier changes. If nothing changed, it prints
`No catalog or tier changes detected.`

### `json`

The serialized `SnapshotDiff` object:

| Field | Meaning |
| --- | --- |
| `generated_at` | When the diff was computed |
| `old_opencode_fetched_at`, `old_intelligence_fetched_at` | Old snapshot provenance |
| `new_opencode_fetched_at`, `new_intelligence_fetched_at` | New snapshot provenance |
| `plan` | Plan used for the comparison |
| `added`, `removed` | Model IDs |
| `status_changes` | Per-model old and new status |
| `pricing_changes` | Per-model changed pricing and allowance fields |
| `capability_changes` | Per-model changed context and benchmark fields |
| `privacy_changes` | Per-model changed privacy fields |
| `tier_changes` | Old and new pick per tier |
| `changes` | A compact per-model list combining the changes |

## Provenance timestamps

All published timestamps are ISO 8601 UTC with second precision and a `Z` suffix:

| Field | Meaning |
| --- | --- |
| `generated_at` | When the picks or ranking were computed |
| `opencode_fetched_at` | When the OpenCode catalogue, prices and docs were fetched |
| `intelligence_fetched_at` | When the AA data was fetched, or `null` when unavailable |

They appear at the top level of `select` and `rank` JSON, in both snapshots in `diff` JSON, in
`env` and `github-output`, and on the first line of every table and rendered report.

## Published artifacts

| Artifact | Contents |
| --- | --- |
| `select.json` | Primary consumer payload from `select --format json --explain --top-n 3` |
| `rank.json` | Every active model ranked by Pareto metrics |
| `models.json` | Status and AA-ranking flag of every catalogue model |
| `plans/go.json`, `plans/go-plus.json`, `plans/go-teams.json` | Top-3 choices per tier for each plan |
| `snapshot.json` | Normalized ingest snapshot |
| `free-matrix.json` | Free pick under each privacy and region flag combination |
| `table.txt` | Human-readable pick table |
| `full-output.txt` | Full stdout and stderr from the run |
| `fetch-log.txt` | Ingest warnings and provenance messages |
| `charts/pareto-frontier.svg`, `charts/catalog-ranking.svg`, `charts/multi-plan-comparison.svg` | SVG charts |

The site's human pages are `README.md` (latest picks), `analysis.md` (Pareto analysis and
catalogue), `data.md` (all data and models) and `usage.md` (the README and CLI usage guide).

## Contract stability

The `select`, `rank` and `diff` JSON output is a public contract for downstream consumers.
Additive fields are safe. Removing or renaming a key needs owner sign-off. `select.json` is the
primary published endpoint, alongside `rank.json`, `models.json`, `plans/*.json` and
`snapshot.json`.

## See also

- [Consume the published JSON](../how-to/consume-published-json.md)
- [How tiers are chosen](../explanation/tier-selection.md)
- [Data sources, caching and stale data](../explanation/data-sources.md)
