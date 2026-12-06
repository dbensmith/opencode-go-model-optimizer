# Consume the published JSON

Run Optimizer refreshes the published picks every eight hours (07:00, 15:00 and 23:00 UTC)
and on pushes to `main`. You do not need to install the CLI to use them.

## Read the primary payload

`select.json` is the consumer contract. One response contains every OpenCode plan:

```bash
curl -s https://dbensmith.github.io/opencode-go-model-optimizer/select.json \
  | jq '.plans | with_entries(.value = {tiers: .value.tiers, fallbacks: .value.fallbacks})'
```

A payload has this shape:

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
  "names": {
    "heavy": "Model A",
    "balanced": "Model B",
    "light": "Model C",
    "free": "Model D"
  },
  "fallbacks": {
    "heavy": ["opencode-go/model-a", "opencode-go/model-e"],
    "balanced": ["opencode-go/model-b", "opencode-go/model-f"],
    "light": ["opencode-go/model-c", "opencode-go/model-g"],
    "free": ["opencode-go/model-d"]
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
  "explanations": {},
  "excluded": [],
  "plans": {
    "go": {
      "plan": "go",
      "tiers": {"heavy": "opencode-go/model-a", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"},
      "names": {"heavy": "Model A", "balanced": "Model B", "light": "Model C", "free": "Model D"},
      "fallbacks": {"heavy": ["opencode-go/model-a", "opencode-go/model-e"], "balanced": ["opencode-go/model-b", "opencode-go/model-f"], "light": ["opencode-go/model-c", "opencode-go/model-g"], "free": ["opencode-go/model-d"]}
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

Model IDs and names are illustrative. The live payload has real catalogue IDs. Each
`plans.<plan>` value has the same schema as the old single-plan payload; common fields such as
`snapshot` and `settings` are repeated inside each entry so a plan can be consumed on its own.

## Understand the fields

| Field | Meaning |
| --- | --- |
| `schema_version` | Version of the all-plan envelope (`1`) |
| `plans` | Map keyed by plan ID; each value is a complete single-plan payload |
| `plans.<plan>.tiers` | Full model ID for each tier. Values can be empty when no eligible model exists |
| `plans.<plan>.names` | Display name for each pick, or an empty string |
| `plans.<plan>.fallbacks` | Ordered candidates per tier when the publisher used `--top-n`; the primary pick is first |
| `snapshot.source` | `live`, `cache`, `stale-cache`, or `file` |
| `snapshot.benchmark_source` | `aa_live`, `aa_cache`, `aa_stale`, or `none` |
| `snapshot.benchmark_error` | The reason a live AA fetch failed, when available |
| `snapshot.benchmark_stats` | Non-sensitive request and remaining-quota telemetry |
| `settings` | The effective filters, profile, price basis and burn basis for the run |
| `generated_at` | When the picks were computed |
| `opencode_fetched_at` | When the OpenCode catalogue and docs were fetched |
| `intelligence_fetched_at` | When the AA benchmarks were fetched; `null` when unavailable |
| `explanations` | Per-tier metrics and rationale, present with `--explain` |
| `excluded` | Dropped models and reasons, present with `--explain` |

The top-level `plan`, `tiers`, `names`, `fallbacks`, `explanations` and `excluded` fields mirror
the primary plan for older consumers. New code should read `plans`; plan IDs are additive, so
ignore any plan you do not recognise.

`plans.<plan>.tiers`, `names` and `fallbacks` are usually all a consumer needs. Read
`plans.<plan>.snapshot` before you show benchmark-derived claims, and read `settings` before you
compare two runs.

## Use fallbacks

The CI publisher runs `select --format json --explain --top-n 3`, so each paid tier normally
has an ordered fallback chain:

```bash
jq -r '.plans["go-plus"].fallbacks.heavy[]?' select.json
```

Try the primary pick first. Move to the next candidate when the primary is unavailable in your
client, or when you want to spread work across providers. A tier can share its primary model
with another tier; the fallback chain is still ordered by the same ranking rules.

## Handle stale intelligence

Check `plans.<plan>.snapshot.benchmark_source` (or the top-level `snapshot` for the primary
plan) before you treat a pick as fresh:

| Value | Meaning | What to do |
| --- | --- | --- |
| `aa_live` | Fetched from Artificial Analysis in this run | Fresh |
| `aa_cache` | Loaded from the local AA cache within its TTL; no live fetch was needed | Fresh enough for the configured TTL |
| `aa_stale` | Cached data used after a failed fetch, or older than the cache TTL | Keep serving, but label the data as stale and show `intelligence_fetched_at` |
| `none` | No benchmark data exists | Paid ranking should have failed; do not present paid picks as current |

A stale run still publishes valid picks. The site shows a stale-intelligence banner with the
cached timestamp, age and fetch error. The CLI prints the same information to stderr. If the
data is stale, tell your users instead of hiding the timestamp.

## Read the other artifacts

| Artifact | Contents |
| --- | --- |
| [`select.json`](https://dbensmith.github.io/opencode-go-model-optimizer/select.json) | All plans: picks, names, fallbacks, settings and explanations |
| [`rank.json`](https://dbensmith.github.io/opencode-go-model-optimizer/rank.json) | Every active model ranked by Pareto metrics |
| [`models.json`](https://dbensmith.github.io/opencode-go-model-optimizer/models.json) | Status and AA-ranking flag of every catalogue model |
| [`plans/go.json`](https://dbensmith.github.io/opencode-go-model-optimizer/plans/go.json) | Alias for the `go` entry in `select.json` |
| [`plans/go-plus.json`](https://dbensmith.github.io/opencode-go-model-optimizer/plans/go-plus.json) | Alias for the `go-plus` entry in `select.json` |
| [`plans/go-teams.json`](https://dbensmith.github.io/opencode-go-model-optimizer/plans/go-teams.json) | Alias for the `go-teams` entry in `select.json` |
| [`snapshot.json`](https://dbensmith.github.io/opencode-go-model-optimizer/snapshot.json) | Normalized ingest snapshot, including catalogue, docs, models.dev and AA data |
| [`free-matrix.json`](https://dbensmith.github.io/opencode-go-model-optimizer/free-matrix.json) | Free-tier pick under each privacy and region flag combination |
| [`table.txt`](https://dbensmith.github.io/opencode-go-model-optimizer/table.txt) | Human-readable pick table |
| [`full-output.txt`](https://dbensmith.github.io/opencode-go-model-optimizer/full-output.txt) | Full stdout and stderr from the optimizer run |
| [`fetch-log.txt`](https://dbensmith.github.io/opencode-go-model-optimizer/fetch-log.txt) | Ingest warnings and provenance messages |

The site's [data page](https://dbensmith.github.io/opencode-go-model-optimizer/#/data) indexes
every artifact and lists the status of every catalogue model.

## Poll from code

Use a plain HTTP GET. The payload is public and needs no authentication:

```python
import json
import urllib.request

URL = "https://dbensmith.github.io/opencode-go-model-optimizer/select.json"

with urllib.request.urlopen(URL, timeout=10) as response:
    payload = json.load(response)

for plan, selection in payload["plans"].items():
    heavy = selection["tiers"]["heavy"]
    if selection["snapshot"]["benchmark_source"] == "aa_stale":
        print(f"{plan}: warning: intelligence data is stale")
```

Cache the response for your own cadence. The publisher refreshes every eight hours; there is no
need to poll more often than that.

## Attribute Artificial Analysis

When you display `aa_iq`, `aa_coding` or `speed_tps`, include:
"Source: Artificial Analysis (artificialanalysis.ai)."

`aa_coding` is the Artificial Analysis Engineering Index. When AA publishes multiple
reasoning-effort rows for the same model family, the optimizer matches the canonical flagship
entry rather than letting a lower-effort variant overwrite it.

## See also

- [Choose models for a workload](choose-models-for-a-workload.md)
- [Output formats and JSON contract](../reference/outputs.md)
- [Data sources, caching and stale data](../explanation/data-sources.md)
