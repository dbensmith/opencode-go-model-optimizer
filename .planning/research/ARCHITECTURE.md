# Architecture Research

**Domain:** v0.2 Control Plane & Ecosystem Signals — integration of capabilities, health, token profiles, schemas, and free-matrix generation into the existing optimizer pipeline
**Researched:** 2026-12-14
**Confidence:** HIGH (internal integration points verified against source; live upstream shapes probed 2026-12-14 — see Sources)

## Standard Architecture

### System Overview

Existing pipeline (unchanged in shape; v0.2 adds two ingest sources and additive
projections at every stage):

```
┌─────────────────────────────────────────────────────────────────────────┐
│ INGEST  src/opencode_go_model_optimizer/ingest/                          │
│  catalogue.py ─┐  docs.py ─┐  models_dev.py ─┐  console.py ─┐            │
│  artificial_analysis.py ─┐  status.py (NEW) ─┐  http.py/cache.py        │
│        └──── concurrent futures in snapshot._fetch_and_build ────┘       │
│                                ↓                                         │
│  snapshot.py → Snapshot{ schema_version, models[NormalizedModel],        │
│                           metadata{benchmark_*, status_* (NEW)} }       │
├─────────────────────────────────────────────────────────────────────────┤
│ ENGINE  src/opencode_go_model_optimizer/engine/                          │
│  criteria.py  SelectionCriteria + privacy_reason / capability_reason* /  │
│               health_reason* (fail-closed) / exclusion_reasons           │
│  tiers.py     _apply_filters → pricing.apply_price_basis →               │
│               pricing.apply_token_profile* → pareto.evaluate_pareto      │
│  pareto.py    UNCHANGED (health/capabilities never enter the math)       │
│  free_tier.py UNCHANGED (recency; gates applied upstream in tiers)       │
│  diff.py      + capabilities/health fields in capability_changes*        │
├─────────────────────────────────────────────────────────────────────────┤
│ FORMATTERS  formatters/{select,rank,table,markdown,diff}.py              │
│  select.py  schema_version:1 envelope, explanations.<tier> +caps/health/  │
│             requests_per_week*, settings +new gate keys*                 │
│  rank.py    model_dump (caps/health ride along) + requests_per_week*     │
├─────────────────────────────────────────────────────────────────────────┤
│ SCRIPTS + CI + PAGES (consumer-facing, outside core src)                 │
│  scripts/render_optimizer_issue.py → models.json (+caps/health proj.*)   │
│  scripts/build_free_matrix.py (NEW, replaces jq loop)                    │
│  scripts/validate_published.py (NEW, schema validation in CI)            │
│  docs/schemas/v1/*.schema.json (NEW, authored + published via Pages)     │
│  run-optimizer.yml → docs-site artifact → publish-pages.yml (unchanged)  │
└─────────────────────────────────────────────────────────────────────────┘
        * = new or modified in v0.2
```

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|------------------------|
| `ingest/status.py` (NEW) | Fetch + parse OpenCode status API; TTL cache; never raises | Mirrors `ingest/models_dev.py` (fetch returns `{}`/None on error) + AA cache helpers from `ingest/artificial_analysis.py` |
| `ingest/models.py` | `Capabilities`, `ModelHealth` nested models; `SNAPSHOT_SCHEMA_VERSION = 5` | Pydantic v2 `BaseModel`, tri-state `bool \| None` fields like `Privacy` |
| `ingest/snapshot.py` | Parallel status future; attach caps/health per model; provenance | Existing `ThreadPoolExecutor` in `_fetch_and_build`; `_SOURCE_LABELS` recorder gains `"status"` |
| `engine/criteria.py` | Fail-closed gates as `*_reason(m, c) -> str \| None` helpers | Exact analogue of `privacy_reason` (criteria.py:52-72) |
| `engine/pricing.py` | `TOKEN_PROFILES` presets + selection-time estimate recompute | Parallel to existing `apply_price_basis` (pricing.py:207-236) |
| `engine/pareto.py` | Pareto math over quality/burn only | **Unchanged** — purity invariant |
| `formatters/select.py` | Additive `explanations` keys + `settings` echo | Existing conditional-emission pattern (`privacy` at select.py:189-195) |
| `scripts/build_free_matrix.py` (NEW) | Per-flag-combo free pick + ZDR projection | Imports core `select_tiers` directly (scripts already import core) |
| `docs/schemas/v1/` (NEW) | Frozen consumer contracts for the 4 published artifacts | Authored JSON Schema, copied to Pages by existing `cp -a docs/. out/site/` |

## Recommended Project Structure

Delta only — no existing module moves (one optional constants relocation, see Pattern 4):

```
src/opencode_go_model_optimizer/
├── ingest/
│   ├── status.py            # NEW: status fetch/parse/cache (mirrors models_dev.py)
│   ├── models.py            # MOD: Capabilities + ModelHealth models, SNAPSHOT_SCHEMA_VERSION 5,
│   │                        #      SnapshotMetadata.status_* fields, fraction constants (opt.)
│   ├── models_dev.py        # MOD: _extract_metadata emits tri-state capabilities
│   ├── snapshot.py          # MOD: status future, caps per-field fill, health attach, create_snapshot params
│   ├── cache.py             # UNCHANGED (read_versioned_json/write_cache_json/cache_path suffice)
│   ├── http.py              # UNCHANGED (get_json + raise_for_status already correct)
│   └── catalogue.py         # UNCHANGED (except optional fraction-constant import move)
├── engine/
│   ├── criteria.py          # MOD: require_*/exclude_* fields, capability_reason, health_reason
│   ├── tiers.py             # MOD: _apply_filters predicates (ONLY place gates must bite)
│   ├── pricing.py           # MOD: TOKEN_PROFILES + apply_token_profile
│   ├── diff.py              # MOD: capability field list (+ health, stretch)
│   ├── pareto.py            # UNCHANGED
│   └── free_tier.py         # UNCHANGED
├── formatters/
│   ├── select.py            # MOD: explain_tiers (+caps/health/per_week), settings_payload (+keys)
│   ├── rank.py              # MOD: requests_per_week next to per_month
│   └── table.py             # MOD (optional/human-only): Req/week column
├── cli_parser.py            # MOD: filt parent += --require-*/--exclude-*; price parent += --token-profile
└── cli.py                   # MOD: _criteria_from_args wiring, _snapshot_block status_*, _preferred_issues

scripts/
├── build_free_matrix.py     # NEW: replaces jq loop in run-optimizer.yml
├── validate_published.py    # NEW: validates out/site artifacts vs docs/schemas/v1 in CI
└── optimizer_issue/common.py# MOD: build_models_rows projects capabilities + health into models.json

docs/
├── schemas/v1/{select,rank,models,free-matrix}.schema.json   # NEW (authored, published via Pages)
├── how-to/consume-published-json.md   # MOD: jq recipes (capability filter, health, stale-status)
└── reference/{outputs,cli}.md         # MOD: new fields/flags

.github/workflows/run-optimizer.yml    # MOD: jq loop → build_free_matrix.py; schema-validation step;
                                       #      fix 8h-comment vs */2-cron discrepancy (see Pitfalls note)
.github/workflows/publish-pages.yml    # UNCHANGED (schemas ride the docs-site artifact)
pyproject.toml                         # MOD (dev only): jsonschema in dependency-groups.dev
tests/                                 # MOD: test_ingest/test_engine/test_formatters/test_cli,
                                       #      NEW test_status.py + test_schemas.py, live/ extensions
```

### Structure Rationale

- **Status lives in `ingest/status.py`, not in `cli.py` or `snapshot.py`:** every external
  source already has one ingest module (`catalogue.py`, `docs.py`, `models_dev.py`,
  `console.py`, `artificial_analysis.py`). A select-time fetch in `cli.py` was rejected:
  it would break offline `--snapshot` determinism, bypass snapshot provenance, and make
  `diff` blind to health drift. Snapshot-baked is the architecture's grain.
- **Schemas live in `docs/schemas/v1/`, never in `src/`:** the binding invariant puts
  consumer artifacts outside the core package. `docs/` is already copied wholesale to the
  Pages site (`cp -a docs/. out/site/` in run-optimizer.yml), so authored schemas publish
  with zero workflow plumbing. Validation logic lives in `scripts/validate_published.py`.
- **Free-matrix generation moves from bash+jq into `scripts/build_free_matrix.py`:**
  scripts already import core (`optimizer_issue/common.py` imports `engine.tiers` and
  formatters). The jq loop (run-optimizer.yml:306-322) string-parses flags and cannot
  project ZDR without `--explain` plumbing; a Python script calls `select_tiers` with
  typed `SelectionCriteria` per combo and projects `privacy` fields directly.

## Architectural Patterns

### Pattern 1: Fail-closed reason helpers in `engine/criteria.py`

**What:** Every opt-in gate is a pure function `*_reason(m: NormalizedModel, c: SelectionCriteria) -> str | None`
returning `None` when the model passes. This is the established `privacy_reason` shape
(criteria.py:52-72): unknown data (`None`) fails when the corresponding criterion is on
(`require_zdr` + `zdr is not True` → excluded).

**When to use:** For all four new gates. Two wirings are mandatory and must stay in sync:

1. `tiers._apply_filters` (tiers.py:52-70) — the actual filter before Pareto/free ranking.
2. `criteria.exclusion_reasons` (criteria.py:85-97) — produces `excluded[].reasons` in
   `select --explain` and the `dropped` reasons in `models.json`.

**Trade-offs:** Today these two sites already duplicate catalogue/privacy logic; adding
capability/health to only one silently desynchronizes `excluded[]` from reality. The v0.2
DRY code goal (PROJECT.md Active) should be taken here: make `_apply_filters` consult the
reason helpers so there is one definition of "excluded and why". Ordering (first match
wins, mirroring current single-reason semantics): catalogue-dropped → privacy →
capability → health → (free | no-benchmark). Capability/health checks must precede the
free-tier early return at criteria.py:93-94, or free models escape the gates in reporting
even though `_apply_filters` filtered them.

**Example:**
```python
# engine/criteria.py — mirrors privacy_reason exactly
def capability_reason(m: NormalizedModel, c: SelectionCriteria) -> str | None:
    caps = m.capabilities
    if c.require_vision and (caps is None or caps.vision is not True):
        return "vision capability not published (enable without --require-vision)"
    if c.require_tools and (caps is None or caps.tool_calling is not True):
        return "tool calling not published (enable without --require-tools)"
    if c.require_reasoning and (caps is None or caps.reasoning is not True):
        return "reasoning not published (enable without --require-reasoning)"
    return None

def health_reason(m: NormalizedModel, c: SelectionCriteria) -> str | None:
    # Unknown health NEVER excludes: absence of data is not an outage.
    # (status_source == "unavailable" therefore makes both flags inert.)
    status = m.health.status if m.health else None
    if c.exclude_outage and status == "outage":
        return "provider status is outage (enable without --exclude-outage)"
    if c.exclude_degraded and status in ("degraded", "outage"):
        return "provider status is degraded (enable without --exclude-degraded)"
    return None
```

Gate semantics decided here (roadmap must not re-litigate):
- Capability gates are **fail-closed on unknown**: user explicitly required vision; `None` ≠ `True` → excluded with reason. This is the `require_zdr` precedent.
- Health gates are **fail-open on unknown**: `None`/unavailable excludes nobody. `--exclude-degraded` is monotone (degraded + outage); `--exclude-outage` is outage only.
- `--prefer` needs no new bypass logic: `_seed_selection` (tiers.py:111-138) operates on the already-filtered pool, so gated-out preferred models simply don't match — but `cli._preferred_issues` (cli.py:292-311) must be extended to report capability/health reasons instead of the generic "not found".

### Pattern 2: Snapshot-baked orthogonal signals, normalized tri-state

**What:** Capabilities and health are fields on `NormalizedModel` (like `privacy`),
populated at ingest, carried through snapshot → criteria → formatters by `model_dump`.
Neither ever reaches `pareto.py`. Nested models in `ingest/models.py`:

```python
class Capabilities(BaseModel):
    """Tri-state model capabilities; None = not published (never inferred)."""
    vision: bool | None = None            # models.dev modalities.input ⊇ {image} (fallback: attachment)
    tool_calling: bool | None = None      # models.dev tool_call
    reasoning: bool | None = None         # models.dev reasoning
    structured_output: bool | None = None # models.dev structured_output ONLY when key present

class ModelHealth(BaseModel):
    """Per-model provider status at snapshot time; absence = unknown, not operational."""
    status: str = "unknown"               # operational | degraded | outage | maintenance | unknown
    reason: str | None = None
    since: str | None = None              # ISO 8601, converted from upstream epoch-ms
    fetched_at: str = ""                  # snapshot's status fetch time (staleness honesty)
```

**When to use:** Always for these two signals. Key grounding facts from the 2026-12-14
live probe of models.dev `opencode-go` provider (49 models):
- Fields are **flat** on each entry, not nested: `attachment`, `reasoning`, `tool_call`,
  `structured_output`, `modalities{input[],output[]}`, `limit{context,output}`.
- `attachment == ("image" in modalities.input)` for 49/49 — use `modalities` as truth
  (it distinguishes video/pdf if ever needed), `attachment` as fallback.
- `structured_output` is **absent for 20/49 and `True` for all 29 present** — absent must
  map to `None`, never `False`. `_extract_metadata` (models_dev.py:16-33) must only emit
  keys actually present upstream; bool-check with `isinstance(v, bool)` (note `numbers.py`
  parsers deliberately reject bools as numbers — the reverse guard applies here).
- `max_output` from PROJECT.md already exists as `ModelLimit.output` and is already
  backfilled from the same payload. **Do not store a duplicate** in `Capabilities`;
  formatters may alias `limit.output` as `max_output` in explanations if the contract
  wants it, but the snapshot stores it once.

Merge semantics: extend `snapshot.merge_catalogue_metadata` with **per-field None-fill**
(the `_merge_privacy` pattern, snapshot.py:142-164), not whole-object fill: catalogue is
authoritative if it ever publishes capabilities, models.dev backfills the gaps. The
current merge (snapshot.py:115-121) checks `if not m.release_date` / `== 0` — follow the
same "only fill missing" discipline per capability field.

**Trade-offs:** Snapshot-baked health can be minutes-to-hours old when a consumer reuses
`--snapshot`. Mitigation is provenance, not freshness: `ModelHealth.fetched_at` +
`SnapshotMetadata.status_source/status_fetched_at` (below) let consumers judge age, and
the CI path fetches+selects in the same job so published `select.json` health is fresh by
construction. `rank.json` gets both fields free via `model_dump(mode="json", exclude_none=True)`
(rank.py:84) — note `exclude_none` drops `health=None` and renders all-`None` capabilities
as `{}`; formatters should construct these two blocks explicitly (as `explain_tiers` already
does for `privacy`) rather than relying on dump behavior.

### Pattern 3: Selection-time recomputation for token profiles (like price basis)

**What:** Request estimates are computed at ingest from console profiles and baked into
the snapshot (`catalogue.estimate_requests`, catalogue.py:122-160). A `--token-profile`
preset therefore cannot be an ingest concern without storing N estimate sets per model.
Instead, presets apply at selection time — exactly where `apply_price_basis` already
transforms costs on copies (pricing.py:207-236, called from `tiers._prepare_models`):

```python
# engine/pricing.py
TOKEN_PROFILES: dict[str, tuple[int, int, int]] = {  # (input, cache_read, output) tokens/request
    "console": (...),  # sentinel: keep snapshot estimates untouched (default, zero behavior change)
    "coding": (...),   # numbers are a phase-research decision — see Confidence
}

def apply_token_profile(models, preset: str, plan: str) -> list[NormalizedModel]:
    """Copies with request_estimate recomputed from the preset mix (zero-cost untouched)."""
```

`SelectionCriteria.token_profile: str = "console"`; `_prepare_models` calls it beside
`apply_price_basis`. Burn (`pareto.compute_burn_pct`) then naturally reflects the preset —
this is input substitution before Pareto, structurally identical to price multipliers,
**not** a Pareto-internal change. The preset numbers themselves are the one genuinely
open research item (console's live default is fetched, not constant — presets must be
chosen as named, documented mixes, e.g. by scaling the console default profile shape).

**Naming hazard:** `--profile` (AA workload: general/engineering/fast, pareto.py:25-29)
and `--token-profile` (token mix) are orthogonal axes with confusingly similar names.
Keep both flag names (PROJECT.md specifies `--token-profile`), echo both in
`settings_payload` (`profile` exists at select.py:125; add `token_profile`), and document
the distinction in `docs/reference/cli.md`.

**Per-week derivation without drift:** `per_week = per_month / 2` and `per_5h = per_month * 0.2`
follow from catalogue.py:29-31 fractions (`_WEEK_FRACTION=0.5`, `_FIVE_HOUR_FRACTION=0.2`).
To avoid duplicating those constants in `engine/`, move the three fractions to
`ingest/models.py` (beside `RequestEstimate`) and import in both `catalogue.py` and
`pricing.py` — `engine` already imports `ingest.models`; importing `ingest.catalogue`
from `engine` would be acyclic but backwards-feeling. Small refactor, same phase.

### Pattern 4: Scripts-owned projections and validation; schemas frozen last

**What:** Everything consumer-facing beyond the CLI JSON (models.json rows, free-matrix,
schemas, validation) lives in `scripts/` + `docs/`, per the binding invariant. Schemas are
**authored** JSON Schema (draft 2020-12) committed at `docs/schemas/v1/`, published by the
existing docs copy, and validated by `scripts/validate_published.py` in the optimize job
**before** artifact upload (failure → no upload → last-good Pages deploy preserved, the
existing invariant). Validation needs a real JSON Schema validator without a runtime dep:
add `jsonschema` to `[dependency-groups].dev` only (runtime deps stay httpx+pydantic),
use it in offline pytest (`tests/test_schemas.py`, schema-vs-formatter drift guard), and
in CI via `uv run --with jsonschema python scripts/validate_published.py ...` (the optimize
job syncs `--no-dev`, run-optimizer.yml:122, so an ephemeral `--with` is the clean seam).

Pydantic's `model_json_schema(mode="serialization")` (verified via Context7) is useful for
the `rank.json`/`models.json` row shape as a *reference* when authoring, but those payloads
are plain dicts assembled by formatters/scripts — hand-authored schemas + a drift-guard
test (every `NormalizedModel` field appears in the rank schema) beats generated schemas
that silently publish formatter bugs as contract.

**When to use:** Schema authoring is the **last** phase. Every additive field (capabilities,
health, `requests_per_week`, `settings.token_profile`/gate keys, free-matrix ZDR rows) must
land first; freezing v1 schemas before them guarantees an immediate v2. All schemas set
`additionalProperties: true` — the additive contract (docs already tell consumers to ignore
unknown keys, consume-published-json.md:35-36) must be machine-expressed, not just prose.

### Pattern 5: Additive-only evolution of published artifacts

**What:** `select.json` keeps `schema_version: 1` forever for additive changes (it is
hardcoded at select.py:115). New data appears as new keys: `explanations.<tier>.capabilities`,
`.health`, `.requests_per_week`; `settings.require_vision` etc.; `snapshot.status_source`.
`free-matrix.json` stays a bare JSON array (current shape, run-optimizer.yml:322) with new
per-row keys — wrapping it in an envelope would break existing jq consumers for zero benefit.

**Example:** `explain_tiers` (select.py:159-201) gains, mirroring the `privacy` block:
```python
explanations[tier]["requests_per_week"] = json_count(est.per_week) if est else None  # NEW line only
explanations[tier]["capabilities"] = m.capabilities.model_dump(mode="json")
if m.health is not None:
    explanations[tier]["health"] = m.health.model_dump(mode="json")
```
`RequestEstimate.per_week` already exists (models.py:64), already serializes in snapshots
and already appears in `diff` pricing (diff.py:101) — only the two formatters lag
(select.py:187-188 emits 5h/month; rank.py:89 emits month only). This is the cheapest
additive change in the milestone and is independent of everything else.

## Data Flow

### Request Flow

```
FETCH (cli fetch / _load_or_fetch_snapshot, snapshot._fetch_and_build)
  catalogue ─┐
  docs ──────┤
  models_dev ┤  (ThreadPoolExecutor, existing futures)
  console ───┤
  AA ────────┤
  status* ───┘  → parse_status() → {model_id: ModelHealth} + overall/source
        ↓  (failure → status_source="unavailable", warning appended, NEVER raises;
        │   recorder gains "status" provenance entry on HTTP success)
  merge_catalogue_metadata: per-field caps fill (models.dev) + health attach by id
  create_snapshot → Snapshot v5 → save_snapshot / cache
        ↓
SELECT/RANK (cli._prepare_selection_context)
  plan_models (deep copy + apply_plan)
        ↓
  tiers._prepare_models: apply_price_basis → apply_token_profile* → _apply_filters
        ↓  (catalogue → privacy → capability* → health* gates; fail-closed)
  pareto.evaluate_pareto (UNCHANGED math) → _allocate_tiers / rank_catalog
        ↓
  formatters: select explanations/settings/snapshot-block (+status_*),
              rank.json (+requests_per_week; caps/health via explicit blocks)
        ↓
SCRIPTS/CI (run-optimizer optimize job)
  select.json / rank.json / plans/*.json (existing jq alias slice unchanged)
  models.json: render_optimizer_issue → build_models_rows (+caps/health from snapshot row)
  free-matrix.json: build_free_matrix.py* (typed criteria per combo → provider pick + ZDR proj.)
  schemas: docs/schemas/v1 copied with docs/ → validate_published.py* → upload artifact
        ↓
PUBLISH (publish-pages.yml, UNCHANGED): last-good preserved on any failure above
```

### State Management

No runtime state stores. Three existing persistence seams, extended not replaced:

1. **Snapshot file/cache** (`ingest/snapshot.py`): v5 written by `model_dump_json`;
   local cache via `save_cached_snapshot`/`load_cached_snapshot` unchanged.
2. **Status cache** (`ingest/status.py`, NEW): mirror the AA pattern
   (`artificial_analysis.py:225-256`): `cache_path("opencode-status.json")`,
   `read_versioned_json(..., STATUS_CACHE_SCHEMA_VERSION=1)`, payload
   `{schema_version, fetched_at, status, models:{id:{...}}}` written via
   `write_cache_json` (cache.py:48-50 — no cache.py change needed).
   Policy mirrors AA semantics inverted for stakes: fresh-within-TTL → `status_cache`;
   live fetch otherwise; live failure → stale cache accepted as `status_stale` (labeled,
   with age derivable from `status_fetched_at`), else `unavailable`. Default TTL 300s,
   env `OPENCODE_GO_STATUS_CACHE_TTL`, threaded like `_aa_cache_ttl` (cli.py:110-121)
   through `fetch_and_build_snapshot(status_cache_ttl=...)`. CI scheduled runs pass `0`
   (live-first, same as AA TTL=0 on schedule). **No Actions cache for status in v1** —
   one extra restore/save pair is unjustified complexity for a 90 KB payload fetched
   live every 2 h; local CLI runs are the cache's beneficiary.
3. **AA cache/cooldown**: untouched.

### Key Data Flows

1. **Capabilities:** models.dev flat fields → `models_dev._extract_metadata` (tri-state,
   present-keys only) → `merge_catalogue_metadata` per-field fill →
   `NormalizedModel.capabilities` → criteria gates + `explanations`/`rank`/`models.json`
   projections. Unmatched models (no models.dev entry) keep all-`None` capabilities;
   snapshot warnings should name them (extend the `MAX_UNMATCHED` live-test pattern,
   tests/live/test_contract.py:48-62).
2. **Health:** status API → `parse_status` → per-model map (service `go` + `free`
   breakdown entries by bare id; catalogue match on `id`, fallback canonical tail) +
   overall status → attached in `create_snapshot` → criteria health gates (unknown-inert)
   → `explanations.<tier>.health` (only when present) + `snapshot.status_source/fetched_at/overall`
   in select payloads (via `cli._snapshot_block`, cli.py:333-345 — inside `snapshot{}`,
   **not** a fourth top-level provenance key; `timestamps.PROVENANCE_KEYS` stays triple).
3. **Token profile:** snapshot estimates (console mix) → `pricing.apply_token_profile`
   recompute on copies → Pareto burn → all three request windows emitted by formatters.
4. **Free-matrix ZDR:** combo criteria → `select_tiers` → pick's `privacy` projected as
   explicit `{zdr, retention_days, trains_on_data}` (+ `capabilities`/`health` passthrough
   when present) per row; `model_id` retained for backward compat.

## New vs Modified Components (explicit)

### NEW files

| File | Purpose |
|------|---------|
| `src/opencode_go_model_optimizer/ingest/status.py` | `STATUS_URL`, `parse_status`, `fetch_status` (never raises), TTL cache load/save mirroring AA helpers |
| `scripts/build_free_matrix.py` | Typed replacement for the jq loop; per-combo pick + ZDR projection |
| `scripts/validate_published.py` | Validates `select.json`/`rank.json`/`models.json`/`free-matrix.json` against `docs/schemas/v1/` |
| `docs/schemas/v1/{select,rank,models,free-matrix}.schema.json` | Frozen v1 consumer contracts |
| `tests/test_status.py`, `tests/test_schemas.py` | Offline status parser/cache tests; schema drift guards |

### MODIFIED files

| File | Change |
|------|--------|
| `ingest/models.py` | `Capabilities`, `ModelHealth`; 2 new `NormalizedModel` fields; `SnapshotMetadata.status_source/error/fetched_at/overall`; `SNAPSHOT_SCHEMA_VERSION` 4→5 (see decision below); optional fraction-constant home |
| `ingest/models_dev.py` | `_extract_metadata`: `vision` (modalities→attachment), `tool_calling`, `reasoning`, `structured_output` — present-keys only, `isinstance(bool)` guard |
| `ingest/snapshot.py` | `fut_status` in `_fetch_and_build`; health attach + caps fill in `merge_catalogue_metadata`; `create_snapshot(status_health=, status_source=, ...)`; `_SOURCE_LABELS[STATUS_URL]="status"` |
| `engine/criteria.py` | `require_vision/tools/reasoning`, `exclude_outage/degraded`, `token_profile` fields; `capability_reason`, `health_reason`; `exclusion_reasons` ordering |
| `engine/tiers.py` | `_apply_filters` consults new reason helpers (single source of truth with `exclusion_reasons`) |
| `engine/pricing.py` | `TOKEN_PROFILES`, `apply_token_profile`, shared fraction imports |
| `engine/diff.py` | `CAPABILITY_FIELDS` += `vision, tool_calling, reasoning, structured_output` (health status: stretch) |
| `formatters/select.py` | `explain_tiers`: `+capabilities, +health (if present), +requests_per_week`; `settings_payload`: gate keys + `token_profile` |
| `formatters/rank.py` | `requests_per_week` in JSON (table column optional) |
| `cli_parser.py` | `filt` parent: `--require-vision/--require-tools/--require-reasoning/--exclude-outage/--exclude-degraded`; price parent: `--token-profile` |
| `cli.py` | `_criteria_from_args` wiring; `_snapshot_block` += `status_source/status_fetched_at/status_overall/status_error`; `_preferred_issues` reasons; status-TTL threading mirroring `_aa_cache_ttl` |
| `scripts/optimizer_issue/common.py` | `build_models_rows`: project `capabilities`/`health` from snapshot/rank rows |
| `.github/workflows/run-optimizer.yml` | jq loop (lines 306-322) → `build_free_matrix.py`; schema-validation step before upload; header-comment cron fix |
| `docs/how-to/consume-published-json.md`, `docs/reference/{outputs,cli}.md`, `docs/explanation/data-sources.md` | New fields/flags, jq recipes, status source |
| `pyproject.toml` | `jsonschema` in dev dependency-group only |
| `tests/fixtures/live_snapshot.json` + literal `4` asserts (`test_ingest.py:150`, `test_cli.py:610`) | Regenerate via `scripts/refresh_test_fixtures.py`; prefer the constant over literals |

### UNCHANGED (explicit non-changes)

`engine/pareto.py`, `engine/free_tier.py`, `ingest/http.py`, `ingest/cache.py`,
`ingest/console.py`, `ingest/docs.py`, `ingest/catalogue.py` (modulo constant import),
`formatters/markdown.py`, `formatters/diff.py`, `.github/workflows/publish-pages.yml`,
`timestamps.py` provenance triple, AA cache/cooldown machinery, `select.json`
`schema_version: 1`.

## Snapshot Version Decision: Bump 4 → 5 (once, in the capabilities phase)

**Decision: bump `SNAPSHOT_SCHEMA_VERSION` to 5 at the start of the capabilities phase,
defining both `Capabilities` and `ModelHealth` shapes in `models.py` at that moment**
(health populated one phase later). One bump for the whole milestone — never two.

Rationale:
1. **The validator is already strict-by-design.** `_validate_snapshot_payload`
   (snapshot.py:309-338) rejects any version ≠ current and requires *every*
   `NormalizedModel` field key present in each model row (only `privacy`/`multipliers`
   are optional). Adding `capabilities`/`health` without a bump either (a) permanently
   grows the optional set — weakening the strictness that exists precisely to catch
   stale/corrupt caches with a clear "re-run fetch" — or (b) makes every v4 file fail
   the missing-key check anyway, which is a bump in all but name and honesty.
2. **House precedent:** `AA_CACHE_SCHEMA_VERSION` was bumped on shape change with a
   comment (artificial_analysis.py:28). Snapshots follow suit.
3. **Snapshots are regenerable local artifacts, not the public contract.** `select.json`
   is the contract (PROJECT.md Constraints) and stays `schema_version: 1` additive-only.
   CI re-fetches snapshots every run (every 2 h — see cron note); `load_cached_snapshot`
   already tolerates rejection by falling through to live fetch / stale-cache guidance
   (cli.py:213-233), and its error message already says "re-run fetch".
4. **Fail-closed semantics differ by version.** A v4 snapshot has *unknown* capabilities
   and health. Silently defaulting those in-place would make `--require-vision` exclude
   everything with no signal about why the data is missing. Version rejection forces the
   honest path: re-fetch, get real data. (Defaults still exist for *newly fetched* models
   whose upstreams genuinely don't publish a field — that's Pattern 2, different thing.)

Accepted cost: `diff` across the boundary (old v4 file vs new v5) fails at
`load_snapshot`. `diff` is a manual operator tool (absent from all workflows); document
"re-fetch the old snapshot after upgrade; cross-version diff unsupported in v0.2" rather
than adding a v4→v5 injection shim to the strict validator. Revisit only if operators
complain.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| models.dev `GET /api.json` | Existing `fetch_models_dev` → extend `_extract_metadata` | Flat per-entry fields (probed). Package UA works (HTTP 200 verified); default urllib UA gets 403 — keep using `ingest.http.get_json`. Only `opencode-go` provider read (models_dev.py:52) — never `opencode` (154 models) which would shadow. |
| OpenCode status API | NEW `ingest/status.py` via `get_json`; catch `httpx.HTTPError` (covers `HTTPStatusError` from `raise_for_status`, `RequestError`) + `ValueError` | **Endpoint correction (probed 2026-12-14):** `https://opencode.ai/api/status` returns the SPA HTML shell (404), *not* JSON. The live JSON API is `https://status.opencode.ai/api/status` (`{updatedAt, stale, status, components[{service,status,reason,since,models,breakdown[{id,status,reason,speed{ttft,tps}]}]}`). Set `STATUS_URL` to the status host; parser must still treat HTML/non-object as `unavailable` (defense in depth, and the live contract test asserts JSON content type). Per-model entries exist only for a small active subset (6 `go` breakdown rows at probe time) — most models legitimately have **no** health entry. Ignore `speed{ttft,tps}` (vanity metric; must not become a ranking input by the back door). Map upstream status vocabulary → `operational\|degraded\|outage\|maintenance\|unknown`; unrecognized → `unknown`. |
| Artificial Analysis | Unchanged | Exit-4/last-good semantics already implement milestone item (1) workflow-side; v0.2 adds tests, not plumbing. |
| OpenCode catalogue/docs/console | Unchanged | Console profiles remain the ingest-time estimate source; token presets recompute at selection time. |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| `ingest/status.py` ↔ `snapshot._fetch_and_build` | `fetch_status(client) -> StatusResult \| None` as a ThreadPool future, exactly like `fetch_models_dev` | Failure = `None` → `status_source="unavailable"` + warning; contrast console profiles which *raise* (snapshot.py:502-507) — status has no such right to fail the snapshot. Recorder: `_SOURCE_LABELS` keyed by exact URL string — status URL must be added or provenance silently omits it. |
| `snapshot` ↔ `criteria` | `NormalizedModel.capabilities/health` fields; `SelectionCriteria` bool flags | No signature changes to `exclusion_reasons(m, c)` — the privacy pattern absorbs both new signals. |
| `criteria` ↔ `tiers` | Reason helpers consulted by both `_apply_filters` and `exclusion_reasons` | **The one place drift can silently break the contract.** Unify here. |
| `pricing` ↔ `tiers` | `apply_token_profile` called in `_prepare_models` beside `apply_price_basis` | Both transform copies; order between them is irrelevant (independent inputs: cost vs estimate). |
| `core formatters` ↔ `scripts/` | JSON files on disk (`select.json`, `rank.json`, `snapshot.json`) | `build_models_rows` and `build_free_matrix` read snapshot rows for caps/health/ZDR — keys must exist in snapshot JSON (v5 guarantees presence, values may be null). |
| `scripts/CI` ↔ Pages | `docs-site` artifact | Schemas publish via existing `cp -a docs/.` — no `publish-pages.yml` change. Validation gate sits *before* upload in run-optimizer.yml. |

## Suggested Build Order

Phases derive directly from dependency edges. Snapshot bump lands **once** (Phase 2).

1. **Capabilities end-to-end** *(foundation; blocks 3, 5, 6)*
   `models.py` (`Capabilities` + `ModelHealth` shapes + `SNAPSHOT_SCHEMA_VERSION=5`) →
   `models_dev._extract_metadata` → `merge_catalogue_metadata` per-field fill →
   `criteria.capability_reason` + `tiers._apply_filters`/`exclusion_reasons` unification →
   `cli_parser`/`cli` flags + `settings_payload` → `explain_tiers.capabilities` →
   `diff.CAPABILITY_FIELDS` → fixture regeneration. Live test: capability coverage gaps named in warnings.
2. **Status/health end-to-end** *(depends on Phase 1's v5 models; parallelizable with 4)*
   `ingest/status.py` (+TTL cache) → `_fetch_and_build` future + metadata/provenance →
   health attach → `criteria.health_reason` + flags → `_snapshot_block.status_*` →
   `explain_tiers.health` → live contract test asserting JSON shape of the real endpoint
   (this test is what would have caught the wrong-host URL).
3. **Token profiles + `requests_per_week`** *(independent; `per_week` half is shippable first as a warm-up)*
   `pricing.TOKEN_PROFILES` + `apply_token_profile` (+ fraction-constant move) →
   `SelectionCriteria.token_profile` → `--token-profile` → formatters emit
   `requests_per_week` (select explanations + rank JSON) → settings echo. **Phase research
   required for preset numbers** (see Confidence).
4. **Free-matrix builder** *(depends on 1–2 for projections; ZDR-only core needs just `privacy`)*
   `scripts/build_free_matrix.py` → replace jq loop in run-optimizer.yml → rows gain
   explicit `{zdr, retention_days, trains_on_data}` + caps/health passthrough.
5. **Frozen v1 schemas + CI validation + consumer docs** *(LAST; depends on 1–4)*
   Author `docs/schemas/v1/*.schema.json` (`additionalProperties: true` everywhere) →
   `scripts/validate_published.py` + offline drift-guard tests → optimize-job validation
   step → jq recipes in `docs/how-to/consume-published-json.md`. Freezing earlier
   guarantees a v2.
6. **Workflow/doc hygiene** *(anytime; do in Phase 1 warm-up)*
   Reconcile run-optimizer.yml header ("every 8 hours", 07/15/23 UTC) and
   docs/how-to/consume-published-json.md:3,91 ("eight hours") with the actual cron
   `0 */2 * * *` (every 2 h). Architecture above assumes **2 h** as probed. Owner picks:
   fix text to 2 h or cron to 8 h — but the comment, docs, and cron must agree before
   status-cache/TTL reasoning is documented anywhere.

**Ordering rationale:** Snapshot shape (1) is the shared dependency — criteria, formatters,
scripts, and schemas all consume fields it defines. Health (2) reuses the same bump and
validator, so it follows immediately. Token profiles (3) touch disjoint code
(`pricing.py` + two formatter lines) and could parallel-run, but share `explain_tiers`
with 1–2 (merge-conflict surface, not a logic dependency). Free-matrix (4) projects
fields that must exist. Schemas (5) freeze the union of everything — by definition last.
Live-contract extensions ride along in 1, 2, and 5; the `live-tests` job, exit-4
neutrality, and publish-only-on-success machinery already exist and need no phase.

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| Current (~50 catalogue models, 2 h CI cadence) | Everything above as-is. Status payload ~90 KB fetched live per run; models.dev ~7 MB parsed per fetch (already the case today). |
| Catalogue growth (hundreds of models) | Snapshot v5 strict-key validation cost is O(models × fields) — fine. Status breakdown subset stays small; per-model attach is a dict lookup. No change needed. |
| Consumer load on Pages | Schemas are static files served alongside JSON; validation cost is CI-side only. No API surface added. |

## Anti-Patterns

### Anti-Pattern 1: Health or capabilities inside Pareto math

**What people do:** Add a health penalty to burn/quality, or filter the frontier by capability inside `evaluate_pareto`.
**Why it's wrong:** Violates the binding invariant and PROJECT.md's "Pareto is the only ranking method". Makes picks non-reproducible from published metrics.
**Do this instead:** Gates live in `criteria`/`_apply_filters` *before* Pareto; Pareto input pool shrinks, math untouched. Token profiles follow the same rule (input substitution pre-Pareto, like price basis).

### Anti-Pattern 2: Select-time status fetch in `cli.py`

**What people do:** Fetch status fresh inside `handle_select` and overlay it on models.
**Why it's wrong:** Breaks offline `--snapshot` reproducibility, bypasses `_SOURCE_LABELS` provenance and snapshot caching, blinds `diff`, and duplicates fetch policy outside ingest.
**Do this instead:** Snapshot-baked `ModelHealth` with `fetched_at` + `status_source` provenance (Pattern 2). Freshness in CI is identical (same job fetches and selects).

### Anti-Pattern 3: Absent upstream field → `False`

**What people do:** `bool(entry.get("structured_output"))` — absent becomes `False`.
**Why it's wrong:** models.dev omits `structured_output` for 20/49 `opencode-go` models (all present values are `True`). Absent means *unknown*; recording `False` poisons fail-closed gates with fabricated negatives and wrongly excludes models under future `--require-structured-output`.
**Do this instead:** Present-keys-only extraction; `None` for absent/unmatched (Pattern 2).

### Anti-Pattern 4: Storing `capabilities.max_output` duplicating `limit.output`

**What people do:** Copy models.dev `limit.output` into both places because PROJECT.md lists `max_output` under capabilities.
**Why it's wrong:** Two sources of truth for one number; they will drift (catalogue vs models.dev backfill already disagree in precedence).
**Do this instead:** Single storage in `ModelLimit.output`; formatter alias if the published contract wants the name.

### Anti-Pattern 5: Schemas in `src/`, or freezing schemas before fields land

**What people do:** Generate schemas from core models into the package; or freeze v1 at milestone start.
**Why it's wrong:** Violates "schemas live in scripts/Pages/docs"; a frozen schema missing capabilities/health/per_week/token_profile is obsolete on arrival and forces an immediate v2.
**Do this instead:** Authored schemas in `docs/schemas/v1/`, validated by scripts, **last** phase (Pattern 4).

### Anti-Pattern 6: Letting status failure fail the snapshot (or silently pass)

**What people do:** Copy the console-profile `raise` (snapshot.py:502-507), or swallow errors with no trace.
**Why it's wrong:** Status is orthogonal metadata — an outage of the status page must not block publishing picks (and the status page being down likely *means* outage, the worst time to lose the signal silently). Conversely silent swallow hides a permanently-wrong URL forever (cf. the `opencode.ai/api/status` 404).
**Do this instead:** Degrade to `status_source="unavailable"` + `status_error` + snapshot warning + live contract test. Loud in metadata, absent in exit codes.

## Sources

- Repo source (primary, HIGH confidence): `ingest/models.py` (SNAPSHOT_SCHEMA_VERSION=4, strict validator consumers), `ingest/snapshot.py` (merge patterns, `_validate_snapshot_payload`, `_fetch_and_build` futures, `_SOURCE_LABELS`), `ingest/models_dev.py`, `ingest/catalogue.py` (fractions, `estimate_requests`), `ingest/cache.py`, `ingest/http.py`, `ingest/artificial_analysis.py` (cache/TTL precedent), `ingest/console.py`; `engine/criteria.py` (`privacy_reason`, `exclusion_reasons`), `engine/tiers.py` (`_apply_filters`, `_seed_selection`), `engine/pricing.py` (`apply_price_basis`), `engine/pareto.py`, `engine/free_tier.py`, `engine/diff.py`; `formatters/select.py` (`explain_tiers`, `settings_payload`), `formatters/rank.py`, `formatters/table.py`; `cli.py` (`_criteria_from_args`, `_snapshot_block`, `_preferred_issues`, `_aa_cache_ttl`), `cli_parser.py` (parent-parser structure); `scripts/render_optimizer_issue.py`, `scripts/optimizer_issue/common.py` (`build_models_rows`); `.github/workflows/run-optimizer.yml` (live-tests job :67-97, jq free-matrix loop :306-322, cron :38 vs comment :3-4, `--no-dev` :122), `publish-pages.yml`, `ci.yml`; `docs/how-to/consume-published-json.md`; `.planning/PROJECT.md` (v0.2 target features, invariants).
- Live probe 2026-12-14 (HIGH for shapes, MEDIUM for status semantics): `GET https://models.dev/api.json` — `opencode-go` provider, 49 models, flat `attachment/reasoning/tool_call/structured_output/modalities/limit` fields; `attachment`↔`modalities.image` agreement 49/49; `structured_output` absent 20/49, `True` 29/29 present. `GET https://opencode.ai/api/status` → 404 HTML SPA (NOT JSON). `GET https://status.opencode.ai/api/status` → 200 JSON `{updatedAt, stale, status, components[{service,status,reason,since,models,breakdown[{id,status,reason,speed}]}]}`; `go`/`free`/`payg` services carry per-model breakdown (6 rows each at probe time, all `operational` — degraded/outage vocabulary inferred from field names, hence MEDIUM).
- Context7 (HIGH): Pydantic `BaseModel.model_json_schema()` incl. `mode="serialization"` and Draft 2020-12 output (`/pydantic/pydantic`); HTTPX `raise_for_status()` raises `HTTPStatusError`, with `httpx.HTTPError` as common base for `RequestError`+`HTTPStatusError` (`/encode/httpx`) — confirms `except httpx.HTTPError` in `fetch_status` covers both, matching existing `models_dev.py:77` style.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Internal integration points (files, seams, gates) | HIGH | Read every named source file; line citations verified |
| Snapshot v5 decision | HIGH | Follows strict-validator behavior + AA cache precedent in-repo |
| models.dev capability mapping | HIGH | Probed live payload for the exact provider consumed |
| Status endpoint + payload shape | MEDIUM | Correct host probed (JSON, 200); only `operational` samples observed — degraded/outage/reason vocabularies inferred; parser must map unknown→`unknown` |
| Token-profile preset numbers | LOW | Console default is fetched live, not a constant in repo; preset mixes need deliberate phase research (measure console profiles for representative coding workloads) |
| Schema validation approach | MEDIUM | Dev-only `jsonschema` vs hand-rolled subset validator is a judgment call; zero-runtime-dep invariant unaffected either way |

---
*Architecture research for: OpenCode Go Model Optimizer v0.2 (Control Plane & Ecosystem Signals)*
*Researched: 2026-12-14*
