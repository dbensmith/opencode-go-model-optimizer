# Output formats and JSON contract

Every query command (`select`, `rank` and `diff`) writes to stdout by default. Use
`-o/--output <file>` for those commands. `fetch` writes the snapshot to `--out <file>` and
prints its status to stderr.

## `select` formats

### `json`

The default. With no `--plan`, the payload is one versioned collection containing every plan:

| Field | Type | Present | Meaning |
| --- | --- | --- | --- |
| `schema_version` | integer | always | Version of the all-plan collection envelope (`1`) |
| `plans` | object | always | Plan ID (`go`, `go-plus`, `go-teams`) to a full single-plan payload |
| `profiles` | object | with `--all-profiles` | Workload profile ID (`general`, `coding`, `reasoning`, `fast`) to a full single-plan payload for this plan; also nested inside every `plans.<id>` entry |
| `plan` | string | always | Primary plan, copied to the top level for compatibility |
| `tiers` | object | always | Primary plan's tier name to full model ID; a tier can be an empty string |
| `names` | object | always | Primary plan's tier name to display name, or an empty string |
| `fallbacks` | object | when `--top-n > 1` | Primary plan's tier name to ordered model IDs; the primary pick is first |
| `snapshot` | object | always | Snapshot provenance; see below |
| `settings` | object | always | Effective run criteria; see below |
| `generated_at` | string | always | When the picks were computed |
| `opencode_fetched_at` | string or null | always | When the catalogue and docs were fetched |
| `intelligence_fetched_at` | string or null | always | When the AA data was fetched |
| `explanations` | object | with `--explain` | Primary plan's tier name to per-tier metrics |
| `excluded` | array | with `--explain` | Primary plan's dropped models and reasons |

Each `plans.<id>` value is exactly the payload that `select --plan <id>` returns, including its
own `plan`, `tiers`, `names`, `fallbacks`, `snapshot`, `settings`, provenance timestamps,
`explanations` and `excluded`. The primary plan is the snapshot's plan (`go` unless the
snapshot was fetched for another plan).

With `--all-profiles`, every plan entry also carries a `profiles` map from workload profile
ID to that plan's full single-plan payload under the profile, and the entry itself (and the
top level for the primary plan) remains the `--profile` payload for backward compatibility.
Profile payloads do not nest further profiles. The published `select.json` is produced with
`--all-profiles`, so it contains picks for every plan under every profile.

Example all-plan shape (abridged):

```json
{
  "schema_version": 1,
  "plan": "go",
  "tiers": {"heavy": "opencode-go/model-a", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"},
  "names": {"heavy": "Model A", "balanced": "Model B", "light": "Model C", "free": "Model D"},
  "snapshot": {"source": "live", "benchmark_source": "aa_live"},
  "settings": {"profile": "general", "price_basis": "blended", "burn_basis": "auto"},
  "generated_at": "YYYY-MM-DDTHH:MM:SSZ",
  "opencode_fetched_at": "YYYY-MM-DDTHH:MM:SSZ",
  "intelligence_fetched_at": "YYYY-MM-DDTHH:MM:SSZ",
  "plans": {
    "go": {"plan": "go", "tiers": {"heavy": "opencode-go/model-a", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"}},
    "go-plus": {"plan": "go-plus", "tiers": {"heavy": "opencode-go/model-e", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"}},
    "go-teams": {"plan": "go-teams", "tiers": {"heavy": "opencode-go/model-f", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"}}
  }
}
```

An explicit `--plan <id>` returns the original single-plan payload with no `schema_version` or
`plans` wrapper; with `--all-profiles` it also carries the `profiles` map.

Example single-plan payload:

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

Present per plan (at `plans.<plan>.explanations`) and copied to the top level for the primary
plan. Keyed by tier. Each entry includes:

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

#### Privacy record

The `privacy` object attached to an explanation contains:

| Field | Meaning |
| --- | --- |
| `trains_on_data` | Whether the endpoint trains on request data |
| `retention_days` | Retention in days; `null` means `Not ZDR` or unknown |
| `zdr` | `true` only when retention is verified as zero days |
| `requires_global_region` | Whether the docs require the workspace Global region |
| `limited_regions` | Advisory regional availability from the Go API |
| `note` | The raw docs note |
| `agreement_valid_until` | ISO date from an agreement note, when published |

#### `excluded`

Present per plan (at `plans.<plan>.excluded`) and copied to the top level for the primary plan.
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

Without `--plan`, one table covers every plan: `Plan`, `Tier`, `Model ID`, `Model Name`,
`Allowance`, `Output Cost`, `Context`. With `--plan`, the table keeps the single-plan columns
`Tier`, `Model ID`, `Model Name`, `Allowance (<plan>)`, `Output Cost`, `Context`. With
`--explain`, adds `IQ`, `BPE`, `Burn %`, `Turn Cost`, and `Price x` when any selected model has
a multiplier.

### `compact`

One line per non-empty tier. Without `--plan`, each line is prefixed with the plan:

```text
go heavy opencode-go/model-a Model A
go balanced opencode-go/model-b Model B
go-plus heavy opencode-go/model-c Model C
```

With `--plan`, the original format is unchanged:

```text
heavy opencode-go/model-a Model A
balanced opencode-go/model-b Model B
```

The display name is omitted when the catalogue has no name.

### `env`

Shell assignments. Without `--plan`, keys are plan-scoped and `OPENCODE_MODEL_PLANS` lists the
available plans:

```text
OPENCODE_MODEL_GENERATED_AT="..."
OPENCODE_MODEL_OPENCODE_FETCHED_AT="..."
OPENCODE_MODEL_INTELLIGENCE_FETCHED_AT="..."
OPENCODE_MODEL_PLANS="go,go-plus,go-teams"
OPENCODE_MODEL_GO_HEAVY="opencode-go/model-a"
OPENCODE_MODEL_GO_HEAVY_NAME="Model A"
OPENCODE_MODEL_GO_PLUS_HEAVY="opencode-go/model-c"
```

With `--plan`, the original keys are used:

```text
OPENCODE_MODEL_HEAVY="opencode-go/model-a"
OPENCODE_MODEL_HEAVY_NAME="Model A"
```

`OPENCODE_MODEL_<TIER>_FALLBACKS` or `OPENCODE_MODEL_<PLAN>_<TIER>_FALLBACKS` is added when
`--top-n` is greater than 1.

### `github-output`

`$GITHUB_OUTPUT` lines. Without `--plan`, the block starts with `plans=<ids>` and uses
`<plan>_<tier>`, `<plan>_<tier>_name`, and `<plan>_<tier>_fallbacks`. With `--plan`, it keeps
the original `generated_at`, `opencode_fetched_at`, `intelligence_fetched_at`, `<tier>`,
`<tier>_name`, and `<tier>_fallbacks` keys.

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
| `select.json` | All-plan, all-profile consumer payload from `select --format json --explain --top-n 3 --all-profiles` |
| `rank.json` | Every available model ranked by Pareto metrics |
| `models.json` | Status and AA-ranking flag of every catalogue model |
| `plans/go.json`, `plans/go-plus.json`, `plans/go-teams.json` | Per-plan aliases derived from `select.json`, with top-3 choices per tier |
| `snapshot.json` | Normalized ingest snapshot |
| `free-matrix.json` | Free pick under each privacy and region flag combination |
| `table.txt` | Human-readable pick table |
| `full-output.txt` | Full stdout and stderr from the run |
| `fetch-log.txt` | Ingest warnings and provenance messages |
| `charts/pareto-frontier.svg`, `charts/catalog-ranking.svg`, `charts/multi-plan-comparison.svg` | SVG charts |

The site's home page (`_home.md`) shows the latest picks and run settings. The other generated
human pages are `analysis.md` (Pareto analysis and catalogue) and `data.md` (all data and models).
The hand-written documentation lives under Guides, Reference and Concepts.

## Contract stability

The `select`, `rank` and `diff` JSON output is a public contract for downstream consumers.
Additive fields are safe. Removing or renaming a key needs owner sign-off. `select.json` is the
primary published endpoint, alongside `rank.json`, `models.json`, `plans/*.json` and
`snapshot.json`.

The all-plan envelope is designed for additive plan changes: `plans` is a map keyed by plan
ID, every plan value uses the same schema, and consumers should ignore unknown plan keys.
Adding a plan is non-breaking. Removing or renaming a plan needs a deprecation period because
a consumer may have hard-coded it. `plans/*.json` remains a compatibility alias; the collection
is the source of truth.

## See also

- [Consume the published JSON](../how-to/consume-published-json.md)
- [How tiers are chosen](../explanation/tier-selection.md)
- [Data sources, caching and stale data](../explanation/data-sources.md)
