# CLI reference

`opencode-go-model-optimizer` is a single executable with four commands.

```text
opencode-go-model-optimizer <command> [options]
opencode-go-model-optimizer --version
```

| Command | Purpose |
| --- | --- |
| `select` | Pick one model per tier for every plan. Default format: `json` |
| `rank` | Rank every available model by Pareto metrics. Default format: `table` |
| `diff` | Compare two snapshots. Default format: `table` |
| `fetch` | Capture a normalized, timestamped snapshot to a file |

## `select`

Selects one model per tier for every OpenCode plan. Omit `--plan` to select `go`, `go-plus` and
`go-teams` from the same snapshot.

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

Passing `--plan <id>` returns the original single-plan payload. Its fields are also copied to the
top level of the all-plan document under the snapshot's primary plan (`go` by default), so older
consumers keep working.

`--top-n N` adds ordered `fallbacks` per tier. `--explain` adds per-tier metrics and rationale,
plus each plan's `excluded` list of dropped models and reasons.

`--all-profiles` selects under every workload profile instead of just `--profile`. JSON nests
a `profiles` map (profile ID to full single-plan payload) inside each plan entry, with the
plan entry itself staying the `--profile` payload; `table` and `compact` print one section
per profile. `env` and `github-output` reject the flag.

See [JSON output](outputs.md) for the full payload contract.

## `rank`

Ranks every available model by Pareto metrics.

```bash
opencode-go-model-optimizer rank
opencode-go-model-optimizer rank --format json
```

The table includes Rank, Model ID, Tier, BPE, IQ, Burn %, Allowance, Output Cost and Release.
Optional `Req/month`, `Privacy` and `Price x` columns appear when the data is available.

## `diff`

Compares catalogue, pricing, status, capability and benchmark, privacy, and tier assignments
between two snapshots.

```bash
opencode-go-model-optimizer fetch --out previous.json
# ...later...
opencode-go-model-optimizer fetch --out current.json
opencode-go-model-optimizer diff --old previous.json --new current.json
```

`--old` is required. `--new` defaults to a live fetch, then your local cache. `--fail-on-change`
exits `2` when anything changed, which is useful in scheduled CI jobs. Use `--format json` for
machine-readable drift reports.

## `fetch`

Captures a normalized, timestamped snapshot:

```bash
opencode-go-model-optimizer fetch --out snapshot.json
```

Ingest problems such as a missing per-plan allowance, an unpublished price, unreachable console
profiles or an AA key that returned no benchmarks are stored in the snapshot's `warnings` list and
printed to stderr. They do not fail the fetch.

## Options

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
that fails them is ignored with a warning. Models without privacy data pass unless `--require-zdr`
or `--max-retention-days` is set. The API's `limited_regions` flag is advisory regional
availability, not the workspace Global setting, so it does not block on its own.

### Selection and command-specific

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

## Environment variables

| Variable | Used for |
| --- | --- |
| `AA_API_KEY` | Artificial Analysis API key. The only required key |
| `OPENCODE_GO_CACHE_TTL` | Default snapshot cache TTL in seconds; accepts `inf` |
| `OPENCODE_GO_AA_CACHE_TTL` | Default AA benchmark cache TTL in seconds; accepts `inf` |
| `XDG_CACHE_HOME` | Cache root; defaults to `~/.cache` |

The cache lives in `$XDG_CACHE_HOME/opencode-go-model-optimizer` and contains
`snapshot-<plan>.json`, `aa-benchmarks.json` and `aa-ratelimit.json`.

## See also

- [Getting started](../getting-started.md)
- [JSON output](outputs.md)
- [Snapshots & offline](../how-to/snapshots.md)
- [Automate in CI](../how-to/automate-in-ci.md)
