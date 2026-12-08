# Snapshots & offline

Use a snapshot when you need a reproducible run, a fast run, no network access, or a before/after
comparison.

## Save a snapshot

```bash
export AA_API_KEY="your-free-artificial-analysis-key"
opencode-go-model-optimizer fetch --out snapshot.json
```

`fetch` writes a normalized snapshot with the catalogue, docs privacy and allowance data,
models.dev metadata, console request estimates and any AA benchmarks. Ingest warnings are stored
in the snapshot's `warnings` list and printed to stderr; they do not fail the fetch.

Set `AA_API_KEY` before `fetch` if you want fresh Artificial Analysis benchmarks. Without a key,
`fetch` can still reuse cached AA data; if no cache exists either, the snapshot has no AA data and
paid ranking from it will fail because Pareto requires benchmarks.

## Select or rank from a snapshot

```bash
opencode-go-model-optimizer select --snapshot snapshot.json --format table
opencode-go-model-optimizer rank --snapshot snapshot.json --format json
```

`--snapshot` makes `select` and `rank` fully offline. They do not fetch the catalogue, docs,
models.dev or Artificial Analysis.

## Diff two snapshots

```bash
opencode-go-model-optimizer diff --old before.json --new after.json
```

`--old` is required. `--new` can be a saved snapshot; when omitted, it defaults to a live fetch and
then the local cache. The table has a provenance header and one section per kind of change:

| Section | What it shows |
| --- | --- |
| Added / removed models | IDs present only in the new or old snapshot |
| Status changes | Active or deprecated transitions |
| Pricing / allowance changes | Prices, allowances, multipliers and request estimates |
| Capability / benchmark changes | Context, max output, AA IQ, AA coding and speed |
| Privacy / region changes | Training, retention, ZDR, Global-region and limited-region flags |
| Tier changes | Old and new pick for each tier |

Use `--format json` for a machine-readable report. `--fail-on-change` exits `2` when anything
changed, which is useful for a scheduled job that should open an issue or notify a maintainer when
a price, benchmark or pick moves:

```bash
opencode-go-model-optimizer diff --old before.json --new after.json --fail-on-change
```

Choose the plan and profile with `--plan` and `--profile`; both are applied to the two snapshots
consistently.

## Use the caches

The CLI keeps three files under `$XDG_CACHE_HOME/opencode-go-model-optimizer`
(default `~/.cache/opencode-go-model-optimizer`):

| File | Contents |
| --- | --- |
| `snapshot-<plan>.json` | The last successful live snapshot for each plan |
| `aa-benchmarks.json` | Artificial Analysis benchmarks |
| `aa-ratelimit.json` | A persisted 429 cooldown window |

Control snapshot reuse:

```bash
# Reuse a cached snapshot for one hour
opencode-go-model-optimizer select --cache-ttl 3600

# Or set the default for the shell
export OPENCODE_GO_CACHE_TTL=3600
```

Control AA benchmark reuse:

```bash
# Accept any cached AA age and fetch live only on a miss
export OPENCODE_GO_AA_CACHE_TTL=inf

# Force a live AA fetch
opencode-go-model-optimizer select --aa-cache-ttl 0
```

The default AA cache TTL is 24 hours. `--aa-cache-ttl` takes seconds; use the environment variable
for `inf`.

## Understand the fallbacks

- If a live snapshot fetch fails, the CLI uses the local snapshot cache of any age, prints a
  warning with its fetch time and age, and reports `snapshot.source: "stale-cache"`.
- If there is no snapshot cache, it fails with an error suggesting `--snapshot` or `fetch`.
- If an AA fetch fails, the CLI uses cached AA benchmarks of any age and reports
  `snapshot.benchmark_source: "aa_stale"` with a warning. With no key, a cache within the TTL is
  reported as `aa_cache`; older cached data is `aa_stale`.
- If no AA data exists at all, `select`, `rank` and `diff` fail. A transient outage exits `4`; a
  real failure exits `1`.

A persisted 429 cooldown short-circuits repeat AA calls before the reset window with zero HTTP
requests. Mid-pagination quota checks abort an incomplete page sequence instead of exhausting the
remaining quota.

## Troubleshoot

| Symptom | Fix |
| --- | --- |
| `live fetch failed ... and no local cache exists` | Run `fetch --out snapshot.json`, then use `--snapshot` |
| `Pareto ranking requires Artificial Analysis benchmarks` | Set `AA_API_KEY`, warm the AA cache, or fetch a snapshot with AA data |
| `benchmark_source` is `aa_stale` | The picks are usable but old; check `intelligence_fetched_at` and refresh when AA recovers |
| `exit 4` in CI | A transient AA failure; treat it as neutral and retry later |
| `exit 1` in CI | A real failure such as a bad key or missing benchmark data |

## See also

- [Automate in CI](automate-in-ci.md)
- [Data & freshness](../explanation/data-sources.md)
- [CLI reference](../reference/cli.md)
