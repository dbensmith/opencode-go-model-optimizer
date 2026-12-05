# Data sources, caching and stale data

The optimizer is an ingest-and-rank pipeline. It does not ship a model catalogue, price list or
benchmark snapshot.

## Sources

| Source | Used for | Fetch behaviour |
| --- | --- | --- |
| OpenCode Go models API | Model IDs, providers, prices, per-plan allowances, training and ZDR flags, price multipliers | Live on each fetch |
| OpenCode Go docs | Privacy table, retention days, agreement notes and Global-region requirements | Live on each fetch |
| models.dev `opencode-go` provider | Release dates, context and output limits when the catalogue omits them | Live on each fetch |
| Go console JavaScript bundle | Per-model token profiles used for request estimates | Scraped and cached in the snapshot |
| Artificial Analysis | Intelligence Index, Engineering Index and output speed | Live with `AA_API_KEY`, or from the local cache |

Pricing class comes from published prices and allowances, never from an ID or name suffix.
Training is a separate published flag.

The models API is authoritative for training and ZDR flags and supplies advisory
`limited_regions`. The docs contribute retention days, notes, agreement dates and the explicit
Global-region requirement. `go.limited_regions` is advisory regional availability, not the
workspace Global setting, so it does not block a model by itself.

## Snapshot lifecycle

1. Fetch the catalogue, docs, models.dev metadata and console profiles in parallel.
2. Try Artificial Analysis when a key is available; otherwise use the cache.
3. Normalize everything into one snapshot with model records, privacy data, request estimates,
   warnings and provenance.
4. Save the snapshot to the local cache and use it for selection, ranking or diffing.

Snapshots record a `sources` block with the URL, HTTP status, fetch time, SHA-256 and byte count
for each upstream document. The bodies are not stored; only digests and metadata.

## Provenance timestamps

| Field | Meaning |
| --- | --- |
| `generated_at` | When the picks or ranking were computed |
| `opencode_fetched_at` | When the catalogue, prices and docs were fetched |
| `intelligence_fetched_at` | When the AA data was fetched; `null` when unavailable |

These timestamps appear in JSON, in `env` and `github-output`, and on the first line of every
table and rendered report. Use them before comparing two runs.

## Caching layers

| Cache | Path | Default TTL | Controls |
| --- | --- | --- | --- |
| Snapshot | `$XDG_CACHE_HOME/opencode-go-model-optimizer/snapshot-<plan>.json` | `0` (always fetch) | `--cache-ttl`, `OPENCODE_GO_CACHE_TTL` |
| AA benchmarks | `$XDG_CACHE_HOME/opencode-go-model-optimizer/aa-benchmarks.json` | 24 hours | `--aa-cache-ttl`, `OPENCODE_GO_AA_CACHE_TTL` |
| AA cooldown | `$XDG_CACHE_HOME/opencode-go-model-optimizer/aa-ratelimit.json` | Until the reset time | Written on a 429; no flag |

`OPENCODE_GO_CACHE_TTL` and `OPENCODE_GO_AA_CACHE_TTL` accept `inf` to use a cache of any age
and fetch live only on a miss. The CLI flags take integer seconds; use the environment variable
for `inf`.

The cache directory defaults to `~/.cache/opencode-go-model-optimizer` when
`XDG_CACHE_HOME` is unset.

## Stale-if-error policy

The OpenCode catalogue is the essential input; Artificial Analysis is the ranking input. The
two have different fallbacks:

- **OpenCode snapshot:** if a live fetch fails, the last cached snapshot of any age is used,
  with a warning and `snapshot.source: "stale-cache"`. If there is no cache, the command fails
  and suggests `--snapshot` or `fetch`.
- **Artificial Analysis:** a cache within its TTL is used as `aa_cache`. If a live fetch fails,
  or no key is set and the cache is outside its TTL, cached benchmarks of any age are used with
  `snapshot.benchmark_source: "aa_stale"`, a loud stderr warning and a banner on the published
  pages. If there is no AA data at all, `select`, `rank` and `diff` fail.
- **Transient AA failures:** a rate limit, local cooldown, 429, AA 5xx, network error or timeout
  exits `4` as a neutral outcome. A bad key (401/403) or another real failure exits `1`.

A persisted 429 cooldown short-circuits repeat calls before the reset window with zero HTTP
requests. During pagination, the client checks remaining quota and aborts before exhausting it.

## Data policy

- **No upstream data is stored in this repository.** No catalogue, docs, pricing or benchmark
  snapshots are committed. Tests use synthetic fixtures with fictional models.
- **Caches are consumer-maintained.** The CLI writes only to the local cache directory. Nothing
  is bundled or pre-populated.
- **Use `fetch --out` to keep your own snapshot.** A snapshot is portable and can be replayed
  with `--snapshot`.
- **Published results include AA-derived selections.** Run Optimizer publishes the CLI's JSON
  output to GitHub Pages, including AA-derived metrics when available. Artificial Analysis
  benchmarks are never committed to the repository.

## Failure modes

| Situation | Result |
| --- | --- |
| Missing per-plan allowance, unpublished price, unreachable console profiles | Recorded in the snapshot's `warnings`; `fetch` still succeeds |
| No AA data at all | `select`, `rank` and `diff` fail; no paid picks are produced |
| Transient AA failure | Exit `4` with the reason on stderr |
| Bad AA key or other real failure | Exit `1` |
| Empty tier with `--strict` | Exit `3` after writing output |
| `diff --fail-on-change` detected changes | Exit `2` |

## See also

- [Consume the published JSON](../how-to/consume-published-json.md)
- [Run offline or from a saved snapshot](../how-to/run-offline.md)
- [How tiers are chosen](tier-selection.md)
- [Architecture](architecture.md)
