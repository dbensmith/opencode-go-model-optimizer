# Stack Research

**Domain:** New v0.2 capabilities only (capabilities, status health, token profiles, published JSON Schemas) on the existing Python CLI
**Researched:** 2026-12-14
**Confidence:** HIGH

## Bottom Line

**Zero new runtime dependencies. Zero new dev dependencies.** Every v0.2 feature is served by the
already-pinned stack — Python 3.15 stdlib + `httpx` + `pydantic` v2 — plus the `jq` binary the
workflows already use. The two genuine traps are not dependency choices but API choices:
(1) published JSON Schemas must be generated with `mode="serialization"` or they falsely type
`"unlimited"` values as `number`, and (2) the milestone-named status URL
`https://opencode.ai/api/status` returns **404 HTML live**; the working endpoint is
`https://status.opencode.ai/api/status` (verified 2026-12-14, see §Health below).

## Recommended Stack

### Core Technologies (unchanged — already installed and pinned)

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.15.2 installed (`>=3.15` in pyproject) | Runtime; `dataclasses`, `datetime`, `json`, `pathlib` | All new logic fits stdlib: presets as frozen dataclasses, epoch-ms conversion, cache files |
| pydantic | 2.14.3 installed (`>=2.12.0,<3`) | Snapshot models, new `Capabilities`/health models, JSON Schema generation + payload validation in CI | `model_json_schema(mode=...)` and `TypeAdapter` are the verified v2 APIs (Context7 `/pydantic/pydantic`); already the validation backbone — no second validator needed |
| httpx | 0.28.1 installed (`>=0.28.1,<1`) | All ingest fetches (models.dev already fetched; status fetch is one more `get_json` call) | `client_scope`/`get_json`/`raise_for_status`/`event_hooks` patterns already in `ingest/http.py` and `snapshot.py`; `MockTransport` already used in `tests/conftest.py` |
| uv / ruff / pytest | existing dev group | Build, lint, tests incl. live-contract job | Schema drift + contract tests are plain pytest; no new test plugins needed |

**`pyproject.toml` requires no edit for v0.2.** Do not bump the ranges gratuitously: the APIs used
below (`model_json_schema(mode="serialization")`, `TypeAdapter.json_schema`, `httpx.MockTransport`,
response `event_hooks`) were verified against the installed 2.14.3 / 0.28.1 via Context7 and by
executing them locally.

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| — none added — | — | — | Every need below maps to stdlib, pydantic, httpx, or existing in-repo helpers (`ingest/http.py`, `ingest/cache.py`, `numbers.json_count`) |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| `jq` (already in workflows) | Free-matrix assembly today; consumer recipes in `docs/` are documentation only | Not a Python dependency; preinstalled on `ubuntu-latest` runners |
| pytest (existing) | Offline schema/contract tests + hardened `live-tests` job | Reuse `mock_http_client` (`httpx.MockTransport`) fixture in `tests/conftest.py`; reuse `live_snapshot` session fixture |

## Installation

```bash
# No change. v0.2 adds no packages:
uv sync   # httpx>=0.28.1,<1 ; pydantic>=2.12.0,<3 ; dev: pytest, pytest-cov, ruff, playwright
```

## Feature-by-Feature Stack Decisions

### 1. Normalized capabilities from models.dev — extend the existing fetch, parse defensively

**Verified live shape** (`GET https://models.dev/api.json`, provider `opencode-go`, 49 models,
fetched 2026-12-14). The current `_extract_metadata` in `ingest/models_dev.py` reads only
`release_date` and `limit.{context,output}`. The upstream entry also reliably provides:

| Normalized field | Upstream source (verified) | Presence in `opencode-go` | Normalization rule |
|------------------|---------------------------|--------------------------|--------------------|
| `vision` | `modalities.input` contains `"image"` (fallback: `attachment` bool) | 49/49; `attachment == has-image-input` for all 49 today | `bool \| None`; `None` when both absent |
| `tool_calling` | `tool_call` bool | 49/49 (all `True` for opencode-go today; 881 `False` exist across other providers) | `bool \| None` |
| `reasoning` | `reasoning` bool in `api.json` (10,102 models checked: always bool) | 49/49 (all `True` today) | `bool \| None`; defensively accept a `{supported: bool}` object too (the documented models.dev v2 shape) so a future upstream switch degrades to known values instead of silently wrong ones |
| `structured_output` | `structured_output` bool | **29/49 only**; absent = unknown, never infer `True` | `bool \| None`; absent → `None` → fail-closed gates exclude the model |
| `max_output` | `limit.output` int | 49/49 | Already backfilled into `ModelLimit.output` by `merge_catalogue_metadata`; mirror into `capabilities.max_output` from the same parsed value — one parse, two field homes |

**Stack choices (opinionated):**

- Add a pydantic `Capabilities` model to `ingest/models.py` next to `TokenCost`/`ModelLimit`
  (same pattern as `cost`, `limit`, `privacy`), all fields `bool | None` / `int | None` with
  `None` defaults. `None` means *unknown upstream*, which is what makes `--require-vision` /
  `--require-tools` / `--require-reasoning` fail-closed for free: gate = `field is True`.
- Extend `_extract_metadata` (models_dev.py) and `merge_catalogue_metadata` (snapshot.py) —
  no new fetch, no new module. models.dev is already fetched every build inside the
  `ThreadPoolExecutor` in `_fetch_and_build` and provenance-recorded by `_SourceRecorder`.
- **Do not bump `SNAPSHOT_SCHEMA_VERSION` (stays 4).** Add `"capabilities"` to the `optional`
  frozenset in `_validate_snapshot_payload` (the existing `{"privacy", "multipliers"}` precedent):
  old v4 caches load with all-`None` capabilities, gates fail closed, next fetch backfills.
  Bumping to 5 would invalidate every cache for an additive, defaulted field — churn without benefit.
- Rank JSON needs no formatter change to *carry* the field (`model_dump(mode="json")` includes it;
  `exclude_none=True` drops unknown subfields — pop an all-empty `capabilities: {}` like the
  existing `canonical_id`/`multipliers` cleanup in `formatters/rank.py` if that noise appears).
  Select explanations should add an explicit `capabilities` block (same precedent as `privacy`).

### 2. OpenCode status ingest — one more `get_json`, metadata-level storage, no cache layer

> **Endpoint discrepancy (flag for roadmap):** the milestone names
> `GET https://opencode.ai/api/status`. Verified live 2026-12-14: that URL returns **404 HTML**
> (SPA fallback), and `opencode.ai/openapi.json` lists no such path (only the local-server
> `/api/vcs/status`). The status page at `https://status.opencode.ai` fetches relative
> `api/status`, i.e. **`https://status.opencode.ai/api/status`** — verified 200 JSON.

**Verified live shape** (`https://status.opencode.ai/api/status`, 2026-12-14): unauthenticated,
`Cache-Control: public, max-age=15, stale-while-revalidate=30`, ~90 KB body dominated by
`incidents`/`history` you must **not** ingest wholesale:

```json
{ "updatedAt": 1797259293773, "since": …, "stale": false, "status": "operational",
  "components": [ {"service": "go", "status": "operational", "reason": "none", "since": …,
                   "breakdown": [{"id": "glm-5.3-flash", "status": "degraded",
                                  "reason": "latency", "speed": {"ttft":…, "tps":…}}], …},
                  {"service": "free", …}, {"service": "payg", …}, … ],
  "incidents": […200 historical…], "notes": [], "history": […56 buckets…] }
```

Status vocabulary observed in components, breakdowns and history: `operational | degraded | outage`.
Breakdown lists are *sampled* (6 models per service), so **absence from a breakdown means
"unknown", never "operational" and never "outage"**.

**Stack choices:**

- New `fetch_status(client)` in a small `ingest/status.py`, mirroring `fetch_models_dev` exactly:
  `get_json` via `client_scope` (10 s timeout, UA header included), catch `httpx.HTTPError, ValueError`
  → return `None` + warning. Health is non-scoring metadata; a status outage must never fail a
  snapshot build (contrast console profiles, which are build-blocking).
- Parse with stdlib dict access + a small pydantic `ModelHealth{status, reason, service}` /
  snapshot-level `Health{status, fetched_at, stale, models}` in `ingest/models.py`. Convert
  `updatedAt` epoch-ms with stdlib `datetime.fromtimestamp(..., tz=UTC)` — no `dateutil`.
- Store at **snapshot level** (`SnapshotMetadata.health`, additive, default `None`), keyed by
  bare model id, preferring the model's own service (`go`/`free`, falling back to any service
  listing that id — `payg` overlaps `go` ids). Do **not** put per-model health on
  `NormalizedModel`: it would bloat every snapshot model, complicate the strict payload
  validator, and age instantly. Extract only `components[].breakdown[]` + top-level fields;
  drop `incidents`/`history`/`speed` at ingest.
- `--exclude-outage` / `--exclude-degraded` are criteria flags (frozen dataclass fields on
  `SelectionCriteria` beside `require_zdr`, checked in `exclusion_reasons` like `privacy_reason`):
  exclude only when health is *known* to match (`status == "outage"` / `in {"outage","degraded"}`);
  unknown health passes. This keeps the gates orthogonal to BPE/Pareto math — health never
  enters scoring.
- **No cross-run cache.** Fetch fresh inside `_fetch_and_build`'s existing `ThreadPoolExecutor`
  alongside catalogue/docs/models.dev/console. Rationale: the endpoint itself allows `max-age=15`;
  a disk cache would present stale health as live (the payload even carries its own `stale` flag —
  record it). If a cache is ever wanted, `ingest/cache.py` (`read_versioned_json`/`write_cache_json`,
  mtime-TTL pattern from `load_cached_snapshot`) is the home — do not add a caching library.
- Register the URL in snapshot.py's `_SOURCE_LABELS` so `_SourceRecorder` captures the same
  provenance digests as every other source (digests only, never bodies). 90 KB through
  `response.read()` in the hook is harmless.
- Offline tests: `httpx.MockTransport` via the existing `tests/conftest.py::mock_http_client`
  fixture (Context7-verified pattern), same as current ingest tests. No `pytest-httpx`.

### 3. `--token-profile` presets + `requests_per_week` — stdlib dataclass, existing math

The estimation pipeline already computes everything: console-scraped
`RequestProfiles(default, by_model)` tuples `(input, cached, output)` →
`catalogue.estimate_requests` already produces `per_week` (line 157) alongside `per_5h`/`per_month`.
`engine/diff.py` already exposes `requests_per_week`; only the select/rank formatters haven't
surfaced it. **No new math and no new types from pydantic are needed.**

**Stack choices:**

- Represent presets as a frozen stdlib dataclass in `engine/pricing.py` (the milestone's named
  home), mirroring the existing frozen-dataclass precedents (`SelectionCriteria`, `RequestProfiles`):

  ```python
  @dataclass(frozen=True)
  class TokenProfile:
      input_tokens: int
      cached_tokens: int
      output_tokens: int

  TOKEN_PROFILES: Mapping[str, TokenProfile] = {
      "default":       …⚠ must reproduce today's console-profile behaviour exactly…,
      "coding-cached": …cache-heavy mix…,
      "interactive":   …low/no-cache, small-output mix…,
  }
  ```

  Plain `dataclasses` + `collections.abc.Mapping` + a `Literal` for CLI choices. Pydantic would
  add nothing here: presets are compile-time constants, never parsed from user/provider input.
- Parameterize, don't duplicate: give `estimate_requests`/`apply_request_estimates` an optional
  profile override so a non-default preset recomputes `per_request = Σ tokens×price / 1e6` with
  the *same* formula, window fractions and `_round_sig`. `default` must remain the console
  per-model profile so published numbers don't move when the flag is absent.
- Surface `requests_per_week` by adding one line each in `explain_tiers` (select.py, beside the
  existing `requests_per_5h`/`requests_per_month`) and `format_rank_json` (rank.py), both via the
  existing `numbers.json_count` (handles `inf → "unlimited"`). Echo `token_profile` in
  `settings_payload` for provenance — additive key in the `settings` block.
- Wire the CLI flag through `cli_parser.py` → `cli.py` `SelectionCriteria(...)` exactly like
  `--require-zdr` today (argparse `choices=[...]`, no validation library).

### 4. Published JSON Schemas (select / models / free-matrix v1) + CI contract tests

**Verified pydantic v2 API** (Context7 `/pydantic/pydantic`, executed locally on installed 2.14.3):

```python
Model.model_json_schema(mode="serialization")   # ← REQUIRED for published payloads
TypeAdapter(T).json_schema(mode="serialization")
```

- `mode="serialization"` is **mandatory**, proven locally: validation mode types
  `monthly_allowance` as `number|null` and `per_5h` as `number`, but the published JSON emits
  `"unlimited"` (string) for infinite values via the existing `field_serializer`s. Serialization
  mode correctly yields `anyOf: [number, string, …]`. Publishing validation-mode schemas would
  make every consumer's validator reject legitimate payloads.
- Output is a Draft 2020-12 dict but carries **no `$schema` key** (verified) — inject
  `"$schema": "https://json-schema.org/draft/2020-12/schema"` and a stable `"$id"`
  (the Pages URL, e.g. `…/schemas/select-v1.json`) when writing files. `$defs`/`$ref` stay
  internal to each file; default `ref_template="#/$defs/{model}"` is correct for standalone files.
- There are **no pydantic models for the three published payloads today** — `select.json` is a
  plain dict from `formatters/select.py::select_json_payload`, `models.json` is a list of row
  dicts from `scripts/optimizer_issue/common.py::build_models_rows`
  (`{model_id, name, status, tiers, aa_ranking, rank, reason}`), and `free-matrix.json` is a bare
  JSON array of `{label, flags, model_id}` assembled by `jq` in the workflow. So v1 schema work =
  define minimal schema-only pydantic models mirroring those dicts, in one new module
  (e.g. `src/opencode_go_model_optimizer/schemas.py`), used **only** for generation + validation,
  never as a replacement internal representation:

  ```python
  class PublishedSelect(BaseModel):
      model_config = ConfigDict(extra="allow")   # additive evolution: new keys never break v1 validation
      schema_version: Literal[1]
      tiers: dict[str, str]
      …only consumer-relied-upon keys as required; everything else optional…
  ```

  `extra="allow"` is deliberate: the contract is additive (`schema_version: 1` never removes/renames
  keys), so the v1 schema must accept future additive keys; required-field checks still catch
  removals/renames. Keep payload shapes unchanged — `models.json` and `free-matrix.json` stay bare
  arrays; the *schema file* is versioned (`models-v1.json`), not the payload wrapper.
- **CI validation without a validator dependency — two layers, stdlib + pydantic only:**
  1. *Drift gate:* offline pytest regenerates each schema from the models and compares
     (`json.loads` equality) against the committed/generated file. Deterministic, no network.
  2. *Payload gate:* validate real CLI output with `Model.model_validate(payload)` /
     `TypeAdapter.validate_json(stdout)` (existing `field_validator`s already accept both
     `"unlimited"` and numbers). Generation step in `run-optimizer.yml` writes schemas into
     `out/site/schemas/` next to the JSON, so Pages and the drift test read the same artifacts.
- Generate via a tiny `scripts/` entry or `python -m` one-off using the models + `$schema`/`$id`
  injection; write with the existing `atomic_write_text`. committed-vs-generated: generate in CI
  into the site artifact (always current) **and** keep the drift test against a checked-in copy
  so PRs fail before merge, not after publish.

### 5. Live contract tests hardening — workflow logic, no stack change

The `live-tests` job in `run-optimizer.yml` already runs `pytest tests/live -m live` with
`OCGO_LIVE=1`, `continue-on-error: true`, status propagation to the summary, on schedule/manual
only; publishing already gates on optimizer exit 0 (`publish-pages.yml` deploys only the
`docs-site` artifact uploaded when `optimizer_status == '0'`), preserving last-good Pages.
v0.2 stack work is only additive tests: capabilities-populated assertions against the existing
`live_snapshot` fixture (tolerating absent `structured_output`), a live status-shape test, and
offline `MockTransport` counterparts. Exit-4 neutrality lives in `pr-ci.yml`/workflow conditionals —
verify, don't re-architect, and add no test-framework dependencies.

### 6. Free-matrix ZDR fields + `jq` recipes — documentation surface

Free-matrix rows are built by `jq` in the workflow today; adding clean per-model ZDR fields
(e.g. `model_id` alongside `zdr`/`retention_days` read from the same model data) needs no new
library — prefer emitting the extra fields from the Python-rendered payload rather than growing
shell `jq` programs, so the published `free-matrix` schema model (§4) can type them.
`jq` consumer recipes in `docs/` are Markdown only; `jq` is already a runner tool, not a dependency.

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| pydantic `model_json_schema(mode="serialization")` + model validation (§4) | `jsonschema` package (`Draft202012Validator`) | Only if an external, non-pydantic-authored schema must be validated. Here schemas are *generated from* the models, so a second validator duplicates the source of truth and adds a dependency |
| `Capabilities` nested pydantic model, all-`None` defaults, snapshot stays v4 | Bump `SNAPSHOT_SCHEMA_VERSION` to 5 for capabilities | If reviewers want strict every-key-present snapshots; costs a cache invalidation cycle for zero consumer benefit (additive field, fail-closed default) |
| Health at `SnapshotMetadata` level, fetched fresh per build | Per-model `health` field on `NormalizedModel` | Never preferred: bloats every model, still needs snapshot-level fetch time/status, complicates the strict payload validator |
| Frozen dataclass `TokenProfile` + `Mapping` presets | pydantic model for presets | If presets ever become user-supplied files needing validation — they are compile-time constants behind an argparse `choices=` list |
| `fetch_status` via existing `get_json`/`client_scope`, fail-soft to `None` | `httpx-retries` / tenacity retry wrapper | Only for build-blocking sources. Health is non-scoring; one attempt + graceful `None` matches the `fetch_models_dev` precedent |
| No HTTP cache (fresh fetch; endpoint `max-age=15`) | `httpx-cache`/`CacheControl` transport | If status were fetched in a hot loop. It is fetched once per snapshot build; caching would mislabel staleness |
| Hand-rolled schema models mirroring payload dicts (§4) | `datamodel-code-generator` or rewriting formatters to emit models | Codegen adds a dev dependency and churn; the three payloads are small and stable. Rewriting formatters risks the additive contract for no gain |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| `mode="validation"` (default) for published schemas | Falsely types `"unlimited"` as `number` — verified locally; consumers would reject valid payloads | `mode="serialization"` (§4) |
| `jsonschema` runtime/dev dependency | Second source of truth; pydantic already generates Draft 2020-12 schemas and validates payloads | `model_json_schema` + `model_validate`/`TypeAdapter.validate_json` in pytest |
| `httpx-cache`, `cachetools`, `diskcache` | `ingest/cache.py` + endpoint `max-age=15` already cover needs; cross-run health caching mislabels staleness | Fresh fetch per build; `cache.py` helpers if ever needed |
| `httpx-retries` / `tenacity` | Adds an indirection for a fail-soft, non-scoring fetch | Single attempt via `get_json`, `except httpx.HTTPError, ValueError → None` |
| `pydantic-settings` | No new configuration surface; existing `os.environ` pattern (`AA_API_KEY`, TTL env vars) suffices | `os.environ` reads in the fetch layer |
| models.dev/OpenCode SDK clients | `api.json` and the status endpoint are plain unauthenticated GETs | Existing `get_json` |
| Playwright for the status page | The status data is a plain JSON endpoint (unlike the JS-bundle console scrape) | `fetch_status` via httpx + `MockTransport` tests |
| `python-dateutil` | Epoch-ms → ISO is one stdlib call | `datetime.fromtimestamp(ms/1000, tz=UTC)` |
| Wrapping `models.json`/`free-matrix.json` in a versioned envelope object | Breaks existing consumers of bare arrays; violates the additive contract | Keep payload shapes; version the *schema files* (`-v1.json`) |

## Stack Patterns by Variant

**If a capability field is absent upstream (e.g. `structured_output` on 20/49 models):**
- Store `None`, publish as absent/`null`, and let `--require-*` fail closed. Never coerce absence to `False`-means-known or to `True`.

**If the status endpoint is unreachable or returns the SPA 404 HTML (wrong host):**
- `raise_for_status`/`ValueError` → `health=None` + warning; snapshot and ranking proceed unaffected. This is exactly why the host must be the verified `status.opencode.ai` — and why the fail-soft path must exist.

**If a published payload gains a key in a future minor change:**
- v1 schemas use `extra="allow"`, so old-schema validation still passes; regenerate schema files and extend the schema models in the same PR, keeping `schema_version: 1`.

**If `--token-profile` is not `default`:**
- Recompute estimates from the preset tuple with the existing formula; echo the choice in `settings`. Absent flag ⇒ byte-identical estimates to today.

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| pydantic 2.14.3 (installed; `>=2.12,<3`) | Python 3.15.2 | `model_json_schema(mode=)`, `TypeAdapter.json_schema(mode=)`, serialization-mode `anyOf` for `float\|str` serializers — all verified by execution, not memory |
| httpx 0.28.1 (installed; `>=0.28.1,<1`) | Python 3.15.2 | `Client(timeout=10.0, headers=…)`, `event_hooks`, `raise_for_status`, `MockTransport` — existing usage plus Context7 verification |
| Python ≥3.15 stdlib | — | `dataclass(frozen=True)`, `datetime.fromtimestamp`, `json`, `pathlib` — no backports needed |

## Sources

- Context7 `/pydantic/pydantic` — `model_json_schema` signature incl. `mode='validation'|'serialization'`, `ref_template`, Draft 2020-12 output; `TypeAdapter.json_schema` / `validate_json` (seam confidence MEDIUM, raised to HIGH by local execution on pydantic 2.14.3)
- Context7 `/encode/httpx` — `Client(timeout=…)`, response `event_hooks`, `raise_for_status`, `MockTransport` testing pattern
- Local execution (installed pydantic 2.14.3 / httpx 0.28.1 / Python 3.15.2): validation- vs serialization-mode schema divergence for `monthly_allowance`/`per_5h`; absence of `$schema` key in generated schemas
- Live fetch 2026-12-14: `https://models.dev/api.json` — `opencode-go` provider, 49 models, capability-field presence/types (§1); cross-provider type census (10,102 models)
- Live fetch 2026-12-14: `https://status.opencode.ai/api/status` — 200 JSON shape, `Cache-Control: max-age=15`, status vocabulary `operational|degraded|outage` (§2); `https://opencode.ai/api/status` — 404 HTML; `https://opencode.ai/openapi.json` — no `/api/status` path
- Repo inspection: `ingest/http.py`, `ingest/models_dev.py`, `ingest/snapshot.py` (`_SourceRecorder`, `_validate_snapshot_payload`, `ThreadPoolExecutor` fetch), `ingest/models.py`, `ingest/catalogue.py::estimate_requests`, `engine/diff.py`, `formatters/{select,rank}.py`, `numbers.json_count`, `scripts/optimizer_issue/common.py::build_models_rows`, `.github/workflows/run-optimizer.yml` (`live-tests` job), `tests/conftest.py::mock_http_client`, `tests/live/`

---
*Stack research for: v0.2 Control Plane & Ecosystem Signals (new features only)*
*Researched: 2026-12-14*
