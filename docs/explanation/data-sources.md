# Data & freshness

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

Snapshots record a `sources` block with the URL, HTTP status, fetch time, SHA-256 and byte count for
each upstream document. The bodies are not stored; only digests and metadata.

Every output carries `generated_at`, `opencode_fetched_at` and `intelligence_fetched_at` (the last
is `null` when AA data is unavailable). Compare those timestamps before comparing two runs. The
field reference is in [JSON output](../reference/outputs.md#provenance-timestamps).

## Caching layers

Three files live under `$XDG_CACHE_HOME/opencode-go-model-optimizer`: the per-plan snapshot, the
AA benchmarks, and a persisted AA cooldown. The snapshot cache defaults to always fetching, the AA
cache to 24 hours, and the cooldown lasts until the reset time. Both TTLs accept `inf` to use a
cache of any age and fetch live only on a miss.

The flags and environment variables that control them are in the
[CLI reference](../reference/cli.md#environment-variables).

## Stale-if-error policy

The OpenCode catalogue is the essential input; Artificial Analysis is the ranking input. The two
have different fallbacks:

- **OpenCode snapshot:** if a live fetch fails, the last cached snapshot of any age is used, with a
  warning and `snapshot.source: "stale-cache"`. If there is no cache, the command fails and
  suggests `--snapshot` or `fetch`.
- **Artificial Analysis:** a cache within its TTL is used as `aa_cache`. If a live fetch fails, or
  no key is set and the cache is outside its TTL, cached benchmarks of any age are used with
  `snapshot.benchmark_source: "aa_stale"`, a loud stderr warning and a banner on the published
  pages. If there is no AA data at all, `select`, `rank` and `diff` fail.
- **Transient AA failures:** a rate limit, local cooldown, 429, AA 5xx, network error or timeout
  exits `4` as a neutral outcome. A bad key (401/403) or another real failure exits `1`.

A persisted 429 cooldown short-circuits repeat calls before the reset window with zero HTTP
requests. During pagination, the client checks remaining quota and aborts before exhausting it.

## Data policy

- **Live data enters tests only as a renamed fixture.** `tests/fixtures/live_snapshot.json`
  is a renamed copy of a published snapshot (real prices, allowances, AA scores and request
  estimates under fictional model names; regenerate with
  `scripts/refresh_test_fixtures.py`). Other fixtures are synthetic; docs, pricing pages and
  raw benchmark snapshots are not committed.
- **Caches are consumer-maintained.** The CLI writes only to the local cache directory. Nothing is
  bundled or pre-populated.
- **Use `fetch --out` to keep your own snapshot.** A snapshot is portable and can be replayed with
  `--snapshot`.
- **Published results include AA-derived selections.** Run Optimizer publishes the CLI's JSON
  output to GitHub Pages, including AA-derived metrics when available. Artificial Analysis
  benchmarks are never committed to the repository.

## See also

- [Consume the published JSON](../how-to/consume-published-json.md)
- [Snapshots & offline](../how-to/snapshots.md)
- [How picks are made](tier-selection.md)
- [Contributing & architecture](../../CONTRIBUTING.md)
