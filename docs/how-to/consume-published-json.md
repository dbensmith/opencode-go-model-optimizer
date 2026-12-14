# Consume the published JSON

Run Optimizer refreshes the published picks every eight hours (07:00, 15:00 and 23:00 UTC) and on
pushes to `main`. You do not need to install the CLI to use them.

## Read the primary payload

`select.json` is the consumer contract. One response contains every OpenCode plan. It is served
from the publishing repository's GitHub Pages site at
`https://<owner>.github.io/ogmo/select.json`, where `<owner>` is the repository owner — the first
component of the repository's `github.com/<owner>/ogmo` URL (see [Source repository]({{REPO_URL}})).
That site may itself redirect to a custom domain owned by the organization site:

```bash
curl -s https://<owner>.github.io/ogmo/select.json \
  | jq '.plans | with_entries(.value = {tiers: .value.tiers, fallbacks: .value.fallbacks})'
```

The shape is one versioned envelope with a map of plans:

```json
{
  "schema_version": 1,
  "plan": "go",
  "tiers": {"heavy": "opencode-go/model-a", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"},
  "snapshot": {"source": "live", "benchmark_source": "aa_live"},
  "generated_at": "YYYY-MM-DDTHH:MM:SSZ",
  "plans": {
    "go": {"plan": "go", "tiers": {"heavy": "opencode-go/model-a", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"}},
    "go-plus": {"plan": "go-plus", "tiers": {"heavy": "opencode-go/model-e", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"}},
    "go-teams": {"plan": "go-teams", "tiers": {"heavy": "opencode-go/model-f", "balanced": "opencode-go/model-b", "light": "opencode-go/model-c", "free": "opencode-go/model-d"}}
  }
}
```

Model IDs and names are illustrative. Each `plans.<plan>` value has the same schema as the old
single-plan payload; common fields such as `snapshot` and `settings` are repeated inside each entry
so a plan can be consumed on its own. The top-level `plan`, `tiers`, `names`, `fallbacks`,
`explanations` and `excluded` fields mirror the primary plan for older consumers. New code should
read `plans` and ignore plan keys it does not recognise.

For every field, see the [JSON output reference](../reference/outputs.md). In practice,
`plans.<plan>.tiers`, `names` and `fallbacks` are all a consumer needs. Read
`plans.<plan>.snapshot` before showing benchmark-derived claims, and `settings` before comparing
two runs.

## Use fallbacks

The CI publisher runs `select --format json --explain --top-n 3`, so each paid tier normally has an
ordered fallback chain:

```bash
jq -r '.plans["go-plus"].fallbacks.heavy[]?' select.json
```

Try the primary pick first. Move to the next candidate when the primary is unavailable in your
client, or when you want to spread work across providers. A tier can share its primary model with
another tier; the fallback chain is still ordered by the same ranking rules.

## Handle stale intelligence

Check `plans.<plan>.snapshot.benchmark_source` (or the top-level `snapshot` for the primary plan)
before treating a pick as fresh:

| Value | Meaning | What to do |
| --- | --- | --- |
| `aa_live` | Fetched from Artificial Analysis in this run | Fresh |
| `aa_cache` | Loaded from the AA cache within its TTL | Fresh enough for the configured TTL |
| `aa_stale` | Cached data used after a failed fetch, or older than the TTL | Keep serving, but label it stale and show `intelligence_fetched_at` |
| `none` | No benchmark data exists | Paid ranking should have failed; do not present paid picks as current |

A stale run still publishes valid picks. The site shows a stale-intelligence banner with the
cached timestamp, age and fetch error; the CLI prints the same information to stderr. If the data
is stale, tell your users instead of hiding the timestamp.

## Poll from code

Use a plain HTTP GET. The payload is public and needs no authentication. Point
`OGMO_SELECT_URL` at your own published copy (for example a fork's Pages site, or the canonical
custom-domain URL this site redirects to) to override the default:

```python
import json
import os
import urllib.request

URL = os.environ.get("OGMO_SELECT_URL", "https://<owner>.github.io/ogmo/select.json")

with urllib.request.urlopen(URL, timeout=10) as response:
    payload = json.load(response)

for plan, selection in payload["plans"].items():
    heavy = selection["tiers"]["heavy"]
    if selection["snapshot"]["benchmark_source"] == "aa_stale":
        print(f"{plan}: warning: intelligence data is stale")
```

Cache the response for your own cadence. The publisher refreshes every eight hours; there is no
need to poll more often.

## Attribute Artificial Analysis

When you display `aa_iq`, `aa_engineering` or `speed_tps`, include:
"Source: Artificial Analysis (artificialanalysis.ai)."

`aa_engineering` is the Artificial Analysis Engineering Index. When AA publishes multiple
reasoning-effort rows for the same model family, the optimizer matches the canonical flagship
entry rather than letting a lower-effort variant overwrite it.

## See also

- [Choose models for a workload](choose-models-for-a-workload.md)
- [JSON output reference](../reference/outputs.md)
- [Data & freshness](../explanation/data-sources.md)
