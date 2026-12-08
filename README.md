# OpenCode Go Model Optimizer

Pareto-efficient `heavy`, `balanced`, `light` and `free` model picks for every OpenCode Go plan,
published as stable JSON.

- **Latest picks:** <https://dbensmith.github.io/opencode-go-model-optimizer/>
- **Consumer JSON:** <https://dbensmith.github.io/opencode-go-model-optimizer/select.json>
- **Documentation:** <https://dbensmith.github.io/opencode-go-model-optimizer/>
- **Source:** <https://github.com/<owner>/opencode-go-model-optimizer>

## What it does

`opencode-go-model-optimizer` reads the live OpenCode Go catalogue, the Go docs privacy and
allowance data, models.dev metadata and Artificial Analysis benchmarks. It normalizes them into
one snapshot, applies eligibility and privacy filters, keeps the Pareto frontier of benchmark
quality against monthly quota burn, and assigns a model to each tier.

Paid picks are Pareto-efficient: a model that is both weaker and more expensive never wins. The
free tier is chosen from published zero-cost models by release recency. Published JSON carries
provenance timestamps, and stale benchmark data is labelled rather than hidden.

```mermaid
flowchart LR
    A["OpenCode catalogue, docs and models.dev"] --> C["Normalized snapshot"]
    B["Artificial Analysis benchmarks"] --> C
    C --> D["Published-data classification and privacy filters"]
    D --> E["Pareto frontier: quality vs quota burn"]
    E --> F["heavy / balanced / light"]
    D --> G["free by release recency"]
```

## Use the published picks

CI refreshes the picks every eight hours (07:00, 15:00 and 23:00 UTC) and on pushes to `main`.
Reading them needs no install or API key.

```bash
# All plans in one response, keyed by plan ID
curl -s https://dbensmith.github.io/opencode-go-model-optimizer/select.json \
  | jq '.plans | with_entries(.value = .value.tiers)'

# One plan's picks
curl -s https://dbensmith.github.io/opencode-go-model-optimizer/select.json \
  | jq '.plans["go-plus"].tiers'
```

`select.json` is the public contract: one versioned document whose `plans` map holds a complete
payload per plan (`go`, `go-plus`, `go-teams`), each with `tiers`, `names`, `fallbacks`, `snapshot`,
`settings` and provenance timestamps. Top-level `plan`, `tiers` and related fields mirror the
primary plan for older consumers. See the
[JSON output reference](https://dbensmith.github.io/opencode-go-model-optimizer/#/reference/outputs)
for every field.

The same site publishes `rank.json`, `models.json`, the per-plan `plans/*.json` aliases,
`snapshot.json` and the full run reports.

## Run it yourself

Requires **Python 3.15+** and a free
[Artificial Analysis](https://artificialanalysis.ai/) API key.

```bash
pipx install opencode-go-model-optimizer
export AA_API_KEY="your-free-artificial-analysis-key"
opencode-go-model-optimizer select --format table
```

Or run it ephemerally:

```bash
uvx opencode-go-model-optimizer select --format table
```

Omit `--plan` to select every plan. Without an AA key the CLI uses cached benchmarks when
available; data outside the cache TTL is marked `aa_stale`, and a run with no benchmark data fails
instead of silently using another ranking method. A transient AA outage exits `4`; a real failure
exits `1`.

## Tiers

| Tier | Best for | How it is chosen |
| --- | --- | --- |
| `heavy` | Complex reasoning and high-stakes work | Best value on the frontier among models with at least 90% of the best quality |
| `balanced` | Cost-effective daily work | Best value on the frontier among models with at least 60% of the best quality |
| `light` | High-throughput, low-latency work | Lowest quota burn on the frontier |
| `free` | Zero-cost experimentation and fallback | Newest eligible zero-price model, then largest context, then model ID |

Tiers may share a model. The allocator fills `heavy`, `balanced` and `light` in order and prefers
unused models, so a tier moves to its next candidate before duplicating an earlier pick.

## Commands

| Command | Purpose |
| --- | --- |
| `select` | Pick one model per tier for every plan (default format `json`) |
| `rank` | Rank every active model by Pareto metrics (default `table`) |
| `diff` | Compare two snapshots (default `table`) |
| `fetch` | Capture a normalized, timestamped snapshot |

See the [CLI reference](https://dbensmith.github.io/opencode-go-model-optimizer/#/reference/cli)
for every option, exit code and environment variable.

## Documentation

The published docs are organized by the job you are doing:

- [Getting started](https://dbensmith.github.io/opencode-go-model-optimizer/#/getting-started) — install, run and read your first selection
- [Consume the published JSON](https://dbensmith.github.io/opencode-go-model-optimizer/#/how-to/consume-published-json)
- [Tune picks for a workload](https://dbensmith.github.io/opencode-go-model-optimizer/#/how-to/choose-models-for-a-workload)
- [Enforce privacy](https://dbensmith.github.io/opencode-go-model-optimizer/#/how-to/enforce-privacy)
- [Snapshots & offline](https://dbensmith.github.io/opencode-go-model-optimizer/#/how-to/snapshots)
- [Automate in CI](https://dbensmith.github.io/opencode-go-model-optimizer/#/how-to/automate-in-ci)
- [How picks are made](https://dbensmith.github.io/opencode-go-model-optimizer/#/explanation/tier-selection)
- [Data & freshness](https://dbensmith.github.io/opencode-go-model-optimizer/#/explanation/data-sources)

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
headless-browser console verification are opt-in. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup,
module layout, architecture and publishing details.

## License

MIT License. See [LICENSE](LICENSE).
