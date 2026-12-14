# Project Research Summary

**Project:** OpenCode Go Model Optimizer — v0.2 Control Plane & Ecosystem Signals
**Domain:** Published-JSON control plane for OpenCode Go model selection (capabilities, status health, token profiles, published JSON Schemas, consumer recipes) on the existing Python CLI
**Researched:** 2026-12-14
**Confidence:** HIGH (roadmap structure and stack; two bounded numeric/enum details remain MEDIUM/LOW — see Gaps)

## Executive Summary

v0.2 is not a new product and not a new ranking system: it hardens an already-validated published-JSON control plane (Pareto over Artificial Analysis quality vs quota burn is the only paid ranking method; free tier uses recency) with two new orthogonal, non-scoring signals — normalized model capabilities and provider health — plus named token-mix presets, frozen v1 JSON Schemas, clean free-matrix ZDR fields, and harder live-contract CI. Experts in this ecosystem (LiteLLM/OpenRouter routers, models.dev as the capability registry, dsh-opencode-go and s-berdia as OpenCode consumers) all treat capability and health as hard pre-filters or published metadata consumed by someone else's router — never blended into the score — and upstream anomalyco/opencode#51362 was closed not-planned, so published JSON plus copy-paste recipes, not a native auto-selector or plugin runtime in this repo, is the supported integration surface.

The recommended approach is deliberately boring: zero new runtime dependencies (Python 3.15 stdlib + pinned pydantic 2.14.3 + httpx 0.28.1 already suffice), capabilities and health baked into the snapshot at ingest through the existing fetch/merge seams, gates implemented as fail-closed reason helpers copied from the proven `--require-zdr` precedent in `engine/criteria.py`, token presets recomputed at selection time exactly like the existing price-basis transform, and schemas frozen **last** — after every additive field has landed — validated in CI against real emitter output before the publish step. Health is the one deliberate asymmetry: safety signals (capability, privacy) fail closed on unknown, the advisory health signal fails open-but-labelled on unknown.

The key risks are silent ones, not loud ones: health `speed.tps` contaminating AA's `speed_tps` and thus Pareto scores; building ingest against the brief's wrong status URL (404 HTML) and shipping permanently-unknown health behind passing fixture tests; absent upstream capability fields coerced to `False` (or models.dev silently overwriting an explicit catalogue `false`); an unprovenanced token preset silently re-ranking tiers; and a v1 schema frozen against hand-imagined shapes instead of real emitter output. Every phase below carries the specific regression or contract test that catches its silent failure mode.

## Cross-Research Conflicts — Resolved Explicitly

The four research files agree on the core design and disagree on four seams. These are adjudicated here, not papered over; the roadmapper should treat the "Synthesis ruling" column as binding unless the named discuss-phase decision overturns it.

| # | Conflict | Positions | Synthesis ruling |
|---|----------|-----------|------------------|
| 1 | **Status endpoint URL** | Brief/PROJECT.md: `https://opencode.ai/api/status`. Stack, Features, Architecture, Pitfalls: that URL live-verified **404 HTML** on 2026-12-14; `https://status.opencode.ai/api/status` returns 200 JSON (~90 KB, `Cache-Control: max-age=15`). | **Canonical: `https://status.opencode.ai/api/status`.** All four files independently probed this. **PROJECT.md line 20 and the milestone brief must be corrected at requirements/plan time** — do not code to the brief URL. Parser must still be JSON-strict (HTML/404 ⇒ `unknown`, never parsed, never raised) with a live structural contract test so a future host move fails loudly. |
| 2 | **Snapshot version bump** | Stack + Pitfalls: **no bump** — stay on v4, add new fields to the validator's `optional` set (`privacy`/`multipliers` precedent), all-`None` defaults, fail-closed gates. Features A3 assumes old snapshots read additively (`null → true/false` in diff). Architecture: **one bump 4→5** in the capabilities phase, defining both `Capabilities` and `ModelHealth` shapes then. | **Recommended default: NO bump (stay v4)** — see rationale below. Recorded as an **explicit open decision for the `/gsd-discuss-phase 2` gate** (capabilities-phase discuss, before any capabilities coding). Silence is not acceptable: whichever way the gate rules, it rules once, in writing. |
| 3 | **Health fail semantics** | Features B3/Anti-Features, Architecture Pattern 1, Stack §2, Pitfalls all converge but phrase it differently. | **Confirmed asymmetry, applied consistently everywhere:** capability/privacy gates are **fail-closed on `null`** (`field is not True` ⇒ excluded, named reason); health filters are **fail-open-but-labelled on unknown** (unknown passes `--exclude-outage`/`--exclude-degraded`, published as `unknown` with provenance). Never unify these into one policy. |
| 4 | **`max_output` storage** | PROJECT.md/Features list it under capabilities; Stack suggests mirroring `limit.output` into `capabilities.max_output`; Architecture (Anti-Pattern 4) + Pitfalls say it already exists as `ModelLimit.output` — do not duplicate. | **Single storage: `limit.output` only. Do NOT add a stored `capabilities.max_output` field.** Formatters may alias `limit.output` as `max_output` in published projections if the contract wants the name, but the snapshot stores the number once, from the one existing parse/backfill. |

### Conflict 2 ruling — snapshot version (rationale and overturn path)

**Why the default is no-bump:** (1) the published `select.json` contract is additive `schema_version: 1` forever, and snapshots are regenerable local artifacts — but `diff --old <yesterday.json>` across the milestone boundary is a documented operator workflow that a pure version rejection breaks for zero consumer benefit (Features A3 explicitly expects v0.1→v0.2 diffs to surface `null → true/false`, not crash); (2) with all-`None` defaults the fail-closed gates make a v4 snapshot *safe* — everything is unknown, `--require-*` excludes with named reasons, next fetch backfills real values; (3) the `optional = {"privacy", "multipliers"}` precedent in `_validate_snapshot_payload` already exists for exactly this additive case; (4) Pitfalls verified the blast radius of a reflexive bump: silently dropped local caches, hardcoded-`4` test churn, published v4 `snapshot.json` unparseable by pinned readers — and the ever-present risk of conflating the snapshot version with the separate `AA_CACHE_SCHEMA_VERSION=2` / `aa-benchmarks-v2-` CI keys, which must not change.

**Architecture's counter-case, acknowledged:** the strict validator exists to catch stale/corrupt caches with a clear "re-run fetch"; permanently growing the `optional` set weakens it, and silently defaulting a v4 file makes `--require-vision` exclude everything with no signal about *why* data is missing. Mitigation if no-bump stands: snapshot warnings must name unmatched/all-unknown capability models (extend the existing `MAX_UNMATCHED` pattern), and `settings`/exclusion reasons already explain every gate outcome in published output.

**If the discuss gate overturns to a bump, do it Architecture's way, exactly once:** bump 4→5 at the start of the capabilities phase defining **both** `Capabilities` and health shapes in `ingest/models.py` at that moment (health populated one phase later — never a second bump in the health phase); add a v4→v5 default-fill migration in `_validate_snapshot_payload` rather than relying on pure version rejection (Pitfalls' required form, preserving cross-boundary `diff`); update every hardcoded-`4` test/fixture; leave `AA_CACHE_SCHEMA_VERSION` and all `aa-benchmarks-v2-` workflow keys untouched; document any remaining cross-version limitation in `docs/`.

### Two further divergences the roadmapper must not lose

- **Health storage location.** Stack: snapshot-level `SnapshotMetadata.health` map keyed by bare model id (not per-model on `NormalizedModel`). Architecture: `health` field on `NormalizedModel` plus `SnapshotMetadata.status_*` provenance. Pitfalls: prefer run-scoped/snapshot-metadata attachment with `fetched_at`, explicitly out of `diff` fields; per-model persistence risks stale health presented as current. **Synthesis lean: snapshot-level storage is canonical; per-model health is a published projection resolved at selection/publication time** (scope-labelled: model → service → `unknown`). This couples to Conflict 2 — a per-model `NormalizedModel` field strengthens the bump-to-5 case, snapshot-level metadata strengthens stay-on-v4. Freeze both decisions together at the discuss gate, before health coding.
- **Status caching.** Stack: no cross-run cache — fresh fetch per build (endpoint allows `max-age=15`; record its own `stale` flag; a disk cache mislabels staleness as live). Architecture: AA-style TTL cache (300 s default, `status_stale` accepted labelled). **Synthesis lean: fresh-fetch for the CI published path in v0.2;** a labelled local-CLI TTL cache is an optional later optimisation, never allowed to block a snapshot or masquerade as live. Decide at the health-phase discuss; default per Stack.
- **Schema generation/validation seam.** Stack: pydantic-only — generate with `mode="serialization"`, schema-only models with `extra="allow"`, validate payloads via `model_validate`/`TypeAdapter`, **no** `jsonschema` dependency. Architecture: hand-authored schemas in `docs/schemas/v1/` + dev-only `jsonschema` (`uv run --with jsonschema` in CI, since the optimize job syncs `--no-dev`). Features D2 leaves the choice to the phase. **Synthesis lean: Stack's pydantic-only seam as default** (zero new deps at all, serialization-mode trap already proven locally), with Pitfalls' emitter-first discipline either way (validate *real* `format_*`/script/workflow output, never hand-written mocks). If the schema-phase planner prefers Architecture's independent-validator seam, that is acceptable — but pick **one** seam explicitly in planning; do not build both systems. Both positions agree on the contract shape: open roots (`additionalProperties` allowed / `extra="allow"`), `required[]` teeth.

## Key Findings

### Recommended Stack

Zero new runtime dependencies and zero new dev dependencies. `pyproject.toml` needs no edit for v0.2 (Architecture's dev-only `jsonschema` is the single contested exception — see seam ruling above). Every feature maps to stdlib, pydantic v2, httpx, or existing in-repo helpers (`ingest/http.py`, `ingest/cache.py`, `numbers.json_count`). Two API choices are the real traps: published schemas **must** use `mode="serialization"` (validation mode falsely types `"unlimited"` values as `number` — locally proven on installed pydantic 2.14.3), and the status URL must be the `status.opencode.ai` host (Conflict 1).

**Core technologies (all already pinned):**
- Python 3.15 stdlib: frozen dataclasses for `TokenProfile` presets, `datetime.fromtimestamp` for epoch-ms — no `dateutil`, no backports
- pydantic 2.14.3 (`>=2.12,<3`): `Capabilities`/health models (all fields `bool | None` / `int | None`, `None` = unknown upstream), JSON Schema generation (`model_json_schema(mode="serialization")`, inject `$schema`/`$id` — output carries no `$schema` key) and payload validation
- httpx 0.28.1 (`>=0.28.1,<1`): one more `get_json` via existing `client_scope` for status; `MockTransport` tests via the existing `tests/conftest.py` fixture — no `pytest-httpx`, no retry/cache libraries
- uv / ruff / pytest / `jq` (already in workflows): offline contract tests reuse existing fixtures; `jq` recipes are documentation only

**What NOT to use:** `mode="validation"` for published schemas; `httpx-cache`/`cachetools`; `httpx-retries`/`tenacity` (health is fail-soft, one attempt ⇒ `None` + warning, mirroring `fetch_models_dev`); `pydantic-settings`; models.dev/OpenCode SDK clients or Playwright for the status page (plain unauthenticated JSON GETs); wrapping bare-array payloads (`models.json`, `free-matrix.json`) in a versioned envelope.

### Expected Features

**Must have (table stakes):**
- **Tri-state capability fields everywhere** (`vision`, `tool_calling`, `reasoning`, `structured_output` as `true/false/null`; see `max_output` ruling) in snapshots, `models.json`, `select.json` — `structured_output` absent upstream (20/49 Go models) is `null`, never `false`; `vision` derived from `image*` modality tokens, **not** the `attachment` boolean (any non-text modality)
- **Fail-closed `--require-vision/--require-tools/--require-reasoning`** on `select`+`rank` (shared filter path incl. free pool, `--prefer` cannot bypass), named exclusion reasons, echoed in `settings`
- **Capability drift in `diff`** (`CAPABILITY_FIELDS`; old snapshots read as `null`, surface `null → true/false`)
- **Scope-labelled `health` metadata** with snapshot provenance (`fetched_at`, upstream status/`stale`): resolution model-breakdown → service → `unknown`; upstream vocabulary (`operational|degraded|outage`) passed through verbatim, unknown strings never coerced to `operational`; absence from the ~6-per-service breakdown means *unknown*, never down
- **Opt-in `--exclude-outage` / `--exclude-degraded`** (degraded is the superset incl. outage; unknown passes — Conflict 3; never blended into BPE)
- **`requests_per_week`** wherever `requests_per_5h`/`requests_per_month` appear (value already computed and already in `diff`; emit via `json_count` so `inf ⇒ "unlimited"`)
- **`--token-profile {default, coding-cached, interactive}`** — `default` = today's console per-model profiles, byte-identical output when the flag is absent (golden regression test); `coding-cached` anchored at the ecosystem-verified 1K input / 44K cache-read / 450 output triple; `interactive` constants frozen and published in-phase (currently unanchored — see Gaps); preset name + triple echoed in `settings`; published CI artifacts stay on `default` (one canonical set)
- **Published `schemas/v1/{select,models,free-matrix}.schema.json`** (Dec 2020-12, versioned `$id`, immutable once published — breaking change ⇒ v2, never in-place edit) with CI contract tests at three layers: offline fixtures on real emitter output, pre-publish gate inside `optimize` **before** artifact upload (failure ⇒ no upload, last-good deploy preserved), live fresh-fetch validation on schedule
- **Free-matrix per-row ZDR fields** (`zdr`/`retention_days`/`trains_on_data`, tri-state: `zdr: null` for unknown, never coerced; rows stay a bare array; every row carries the keys incl. failure rows)
- **Runnable `jq` recipes in `docs/`**: agent `fallback_models` chain (fallbacks[0] is primary — consumers list successors), one named v2 plugin-options form, ZDR-only free pick with `select(.zdr == true)` (never jq `//`/truthiness on `zdr`)
- **Live-contract hardening with neutral transient handling:** generated-artifact contract violations block publish; transient metadata-source failures (status 5xx/HTML, models.dev error) degrade to `unknown` + loud warning + provenance, never block; AA exit-4 semantics unchanged; console-profile scrape stays the one hard-failing source

**Should have (competitive differentiators):**
- Published `structured_output` (+ `max_output` alias) without a `--require-structured-output` flag — routers can gate in jq immediately; the flag is a future one-liner on consumer demand
- Health provenance granularity (`scope: "model"|"service"`, `reason`, `since` passthrough) letting consumers choose their own fail-closed policy
- Preset constants emitted in JSON (`settings` token triple), not just documented — docs drift, emitted constants don't
- Schema `$id`s resolvable and linked from the data page beside the artifacts they describe
- Settings-aware `diff` narrative ("why did my picks change?" for capability/health-driven exclusions)

**Defer (v2+ / after validation):**
- `--require-structured-output` flag (trigger: consumer asks)
- Health badge column on Docsify pages (trigger: users reading `models.json` by hand)
- models.dev `canonical_model_id` lab-level capability backfill (only if `null` rates prove material; gated fields are 49/49 today)
- Quota calibration against real usage exports (needs a credentialed local source; out of the public-endpoint model)

**Anti-features (explicitly rejected, all four files concur):** blending health/capabilities into BPE or any score; fail-open capability/privacy gates; fail-closed health gates; invented per-model health for untracked models; `attachment` as the vision signal; inferring capabilities from model-id/name strings; native auto-selection, plugin runtime, or config-file mutation in this repo (#51362 closed not-planned); a live dashboard/per-minute polling here; `additionalProperties: false` at schema roots or in-place v1 edits; one published artifact per token-profile/filter combination.

### Architecture Approach

The existing pipeline shape is unchanged; v0.2 adds one ingest module and additive projections at every stage, with `engine/pareto.py` and `engine/free_tier.py` explicitly untouched. Health/capabilities are snapshot-baked orthogonal signals (never a select-time fetch in `cli.py` — that would break offline `--snapshot` determinism, bypass provenance, and blind `diff`), gates live in `engine/criteria.py` reason helpers consumed by both `tiers._apply_filters` and `exclusion_reasons` (unify these two sites — today they duplicate logic and desync silently), and token presets apply at selection time beside `apply_price_basis`. Everything consumer-facing beyond CLI JSON (schemas, free-matrix builder, validation) lives in `scripts/` + `docs/`, published via the existing `cp -a docs/.` Pages copy with `publish-pages.yml` unchanged.

**Major components:**
1. `ingest/status.py` (NEW) — fetch/parse status feed, never raises, returns `None` + warning on any failure; tolerant two-layer parser (unknown enum ⇒ `unknown`, `type(v) is bool` guards, epoch-ms sanity-checked, incidents/history/speed discarded at ingest — current state only from `components[].breakdown[]`)
2. `ingest/models.py` + `models_dev.py` + `snapshot.py` (MOD) — `Capabilities` tri-state model; per-source alias tables (catalogue nested `capabilities.{tools,reasoning}.supported` + MIME `image/*` tokens; models.dev flat `tool_call`/`reasoning`/`structured_output?`/short modality tokens); **per-field None-fill merge with catalogue authoritative** (copy `_merge_privacy` discipline — the existing `if not m.x` idiom would overwrite an explicit catalogue `false` with models.dev's all-true values and turn `--require-tools` into a no-op); status future in the existing `ThreadPoolExecutor`; status URL registered in `_SOURCE_LABELS` (digest-only provenance)
3. `engine/criteria.py` + `tiers.py` (MOD) — `capability_reason` fail-closed, `health_reason` fail-open-on-unknown, ordering catalogue → privacy → capability → health **before** the free-tier early return and before Pareto; `_preferred_issues` extended to name capability/health reasons
4. `engine/pricing.py` (MOD) — named `TOKEN_PROFILES` table + `apply_token_profile` selection-time recompute beside `apply_price_basis`; shared window-fraction constants moved to `ingest/models.py` (no duplicated 20/50/100 constants); `--token-profile` vs AA `--profile` orthogonality documented and both echoed in `settings`
5. `scripts/build_free_matrix.py` (NEW, replaces the workflow `jq` loop) + `scripts/optimizer_issue/common.py` (MOD) — typed `select_tiers` per flag combo, projects tri-state ZDR (+ caps/health passthrough) per row
6. `docs/schemas/v1/` (NEW) + validation in `scripts/` — frozen last, validated inside `optimize` before upload, copied into `out/site/` atomically with the data

**Health mapping rule (Pitfalls-verified, stricter than fuzzy repo habit):** exact `NormalizedModel.id` equality against the **`go` component breakdown only** — no `norm_name`, no `-free` stripping, no `payg`/`free` merges (overlapping ids carry different per-plan states; most `free` ids aren't catalogue ids at all — `jev-1.13` vs catalogue `jev-1.14` drift is already visible). Unmatched ⇒ `unknown`, and the monitored six rotate weekly — churn is normal, not an incident.

### Critical Pitfalls

1. **Silent BPE contamination by health signals** — status `speed.tps` written into AA's `speed_tps` rewrites every paid tier via the `fast` profile; filtering after Pareto leaves excluded models inside frontier denominators so `select`/`rank` disagree. Avoid: health in a separate object `pareto.py`/ranking keys never read; gates only in `_apply_filters` pre-Pareto; shuffled-health regression test (identical BPE/tiers/rank with health permuted or removed).
2. **Wrong status URL** — brief's `opencode.ai/api/status` 404s (HTML). Avoid: canonical `status.opencode.ai` constant (Conflict 1), fetch via `client_scope` (bare urllib UA got 403 in probes), live structural probe.
3. **Status ID mapping errors / false precision** — only ~6 most-used models per plan are monitored. Avoid: exact-id `go`-only matching, `unknown` for everything else, coverage-invariant test (`monitored ⊆ go-breakdown ∩ catalogue`), current state from breakdowns never from the 200-entry `incidents[]` history.
4. **Capability key mismatches + merge overwrite** — neither source speaks the target vocabulary; models.dev is all-true where the catalogue says `supported: false` for 6/37. Avoid: per-source alias tables with recorded-shape fixtures, tri-state `bool | None`, catalogue-wins per-field None-fill, gates as `is not True` only.
5. **Snapshot version breakage** (Conflict 2) — a reflexive bump breaks `diff --old`, drops caches, and tempts conflation with the untouched AA cache version. Avoid: default stay-on-v4 per ruling; if bumped, exactly one bump with validator migration.
6. **Token-preset magic numbers** — estimates are baked at ingest, presets are selection-time; unversioned tuples re-rank tiers invisibly and `_round_sig` hides the change. Avoid: named versioned preset table, selection-time recompute only, preset+triple in `settings`, golden test that no-flag output is byte-identical, `requests_per_week` always via `json_count` (never raw `Infinity` JSON).
7. **Schema freezes the wrong shape / breaks the publish chain** — emitters produce conditional keys, `exclude_none` absences, `"unlimited"` unions, `--all-profiles` nesting, and free-matrix `"Error"`/`"None"` sentinels. Avoid: emitter-first audit and contract tests on real output, open roots with `required[]` teeth, validation before the upload step folded into real-failure semantics (never exit-4 masquerade), schemas in `out/site/` before upload. Free-matrix emitter fixes (sentinel decision) land **before** its schema freezes.
8. **Live tests becoming flaky/blocking** — asserting AA outcomes, exact breakdown ids, or dual-source capability coverage (18/49 skew vs `MAX_UNMATCHED=2`) goes permanently red on transients/rotation. Avoid: classify assertions structural (assert) vs coverage/values (warn-or-skip) vs transient (skip, mirroring `test_select_yields_paid_tiers`); `live-tests` stays parallel + `continue-on-error`, never added to `optimize.needs`; no secrets required.
9. **Status fetch wired blocking** — a raising status future in `_fetch_and_build` aborts the snapshot or triggers the stale-catalogue fallback in `cli.py`, turning status weather into optimizer weather. Avoid: best-effort module, wrapped `.result()`, offline test proving snapshot builds with status forced to 404/403/timeout and exit codes unchanged; health excluded from `diff` capability fields.
10. **Credential leakage** — `AA_API_KEY` sits in the shared-client job env; auth headers set client-wide or echoed into warnings would leak to the public status host and onto published Pages (`fetch-log.txt` is public). Avoid: status requests carry `User-Agent` only, per-request AA header unchanged, mock-transport header-absence test, warnings carry type+status-code only, provenance digests never bodies.

## Implications for Roadmap

Based on research, suggested phase structure (5 phases):

### Phase 1: Capabilities End-to-End
**Rationale:** Foundation — the snapshot shape is the shared dependency for criteria, formatters, scripts, and schemas; A2's fail-closed gates are actively dangerous against a not-yet-existing field (all-`null` excludes everything), so fields must land before/with gates in one phase. Starts with the **Conflict 2 (+ health-storage) discuss gate**: no-bump default vs one-bump path, recorded before coding.
**Delivers:** `Capabilities` tri-state model + per-source alias extraction (catalogue authoritative, None-fill merge) → snapshot → fail-closed `--require-vision/--require-tools/--require-reasoning` (`capability_reason` unified across `_apply_filters`/`exclusion_reasons`, free pool included, `--prefer`-safe) → `settings` echo + named reasons → `explanations.capabilities` + `models.json` projection → `diff` coverage. `max_output` published as formatter alias over the single `limit.output` storage (Conflict 4). Fixture regeneration.
**Addresses:** Features A1, A2, A3; differentiators (published `structured_output`/`max_output` without a flag).
**Avoids:** Pitfalls 1 (capability orthogonality test), 4 (two-layer tolerant parsing), 5 (alias tables, merge discipline), 6 (snapshot ruling).

### Phase 2: Status / Health End-to-End
**Rationale:** Reuses Phase 1's snapshot/validator decision exactly once; depends on the frozen mapping rules before any fixture test is written against a URL (Features: settle B1's URL before B2/B3 tests). Parallelizable with Phase 3 (shared `explain_tiers` merge surface is the only coupling).
**Delivers:** `ingest/status.py` against canonical `https://status.opencode.ai/api/status` (PROJECT.md/brief corrected same phase) → tolerant parser (unknown enums pass through, `speed`/incidents/history discarded) → exact-id `go`-breakdown mapping with scope-labelled resolution (model → service → `unknown`, upstream vocabulary + `reason`/`since` preserved) → snapshot provenance (`fetched_at`, source, upstream `stale`) → opt-in `--exclude-outage`/`--exclude-degraded` (Conflict 3 asymmetry) → `explanations.health` + `models.json` projection. Best-effort by construction: forced-404 builds still succeed with `health=unknown`.
**Addresses:** Features B1, B2, B3; differentiator (health provenance granularity).
**Avoids:** Pitfalls 1 (shuffled-health BPE golden test; status `tps` never touches `speed_tps`), 2 (canonical URL + live JSON probe), 3 (coverage invariant), 4 (wire-boundary `Literal` ban), 9/10 (degradation contract, non-blocking fetch), 11 (UA-only requests, header-absence test).
**Uses:** Stack fresh-fetch default (no cross-run cache v0.2 — see divergence ruling).

### Phase 3: Token Profiles + `requests_per_week`
**Rationale:** Independent of Phases 1–2 except for the shared `explain_tiers` surface; `requests_per_week` alone is the cheapest additive win in the milestone (value already computed, already in `diff`) and can land as this phase's warm-up before the preset recompute.
**Delivers:** `TOKEN_PROFILES` named table in `engine/pricing.py` (`default` = console per-model sentinel, byte-identical when flag absent; `coding-cached` = 1K/44K/450; `interactive` = frozen in-phase triple) → selection-time `apply_token_profile` beside `apply_price_basis` (works on offline `--snapshot`, unlike an ingest-time design) → `--token-profile` on select/rank → `requests_per_week` in explanations + rank JSON via `json_count` → `settings` echoes `token_profile` + resolved triple (+ existing AA `profile`, kept distinct).
**Addresses:** Features C1, C2, C3; differentiators (emitted preset constants).
**Avoids:** Pitfall 7 (one layer only — selection-time; golden default test; week/5h/month ratio invariants; burn changes only via `per_month`).

### Phase 4: Free-Matrix ZDR Fields + Consumer Recipes
**Rationale:** Projects fields that must exist (privacy today; caps/health from Phases 1–2 as passthrough); the Python builder must replace the `jq` loop **before** schemas freeze, because the emitter's sentinel/shape decisions become contract in Phase 5.
**Delivers:** `scripts/build_free_matrix.py` (typed criteria per combo → pick + explicit tri-state `{zdr, retention_days, trains_on_data}` per row, `model_id` retained, bare-array shape unchanged) replacing the workflow `jq` loop; explicit decision on `"Error"`/`"None"` failure sentinels (migrate to typed `null` before freeze if no consumer relies on the strings, else freeze them deliberately); `docs/` recipes — agent `fallback_models`, one named v2 plugin-options form, ZDR-only `select(.zdr == true)` pick — each verified runnable against fixture artifacts.
**Addresses:** Features E1, E2; differentiator (all three fallback recipe shapes).
**Avoids:** Pitfalls 8's emitter-first half (ZDR semantics: no jq `//` on tri-state, failure rows carry `zdr: null` not dropped keys).

### Phase 5: Frozen v1 Schemas + CI Contract Validation + Live-CI Hardening + Docs Freeze
**Rationale:** Schemas freeze the union of everything — by definition last; freezing earlier guarantees an immediate v2. Live-contract extensions ride in Phases 1–2 as structural tests, but the classifying discipline (assert/warn/skip) and the publish-gate wiring are this phase's deliverable.
**Delivers:** Emitter-first audit (real `--all-profiles`, no-`--explain`, `exclude_none`, `"unlimited"`, sentinel shapes) → `schemas/v1/{select,models,free-matrix}.schema.json` (2020-12, immutable versioned `$id`s, open roots + `required[]` teeth; generated via serialization-mode pydantic models per Stack default — or the explicitly chosen dev-`jsonschema` seam, one only) committed under `docs/schemas/v1/` and copied into `out/site/` atomically with data → validation inside `optimize` **before** upload (failure ⇒ no upload, last-good preserved, never exit-4 semantics) → offline drift/payload tests on real emitter output → scheduled live validation of published artifacts with transient-neutral classification (`live-tests` stays parallel + `continue-on-error`) → final docs (`reference/cli`, `reference/outputs`, how-to recipes re-verified against published artifacts, cron-comment reconciliation: header/docs say 8h, cron is `0 */2 * * *` — owner fixes text or cron so all three agree).
**Addresses:** Features D1, D2, D3, F1; differentiators (resolvable `$id`s linked from the data page, settings-aware diff narrative).
**Avoids:** Pitfalls 8 (publish chain), 9 (assertion classification), 11 (artifact secret-grep).

### Phase Ordering Rationale

- **Fields before gates, gates before projections, projections before schemas** — every dependency edge in Features' graph points this way; half-landed filters (gates against missing fields) and early-frozen schemas are the two documented undebuggable states.
- **Health immediately after capabilities** because both consume the one snapshot-shape decision (Conflict 2 + storage location); a second snapshot change in the health phase is the failure mode the ruling exists to prevent.
- **Token profiles third** — disjoint code (`pricing.py` + two formatter lines) from Phases 1–2, parallelizable with Phase 2; only the `explain_tiers` edit surface couples them.
- **Free-matrix before schemas** because its emitter shape (sentinels, new row keys) becomes frozen contract in Phase 5; recipes draft against fixtures in Phase 4 and are re-verified against published artifacts in Phase 5.
- **Publish-chain safety is preserved throughout, not rebuilt:** publish-only-on-success, exit-4 AA neutrality, and last-good Pages deploys already work; Phases 2 and 5 slot degradation/validation into those existing seams rather than replacing them.

### Research Flags

Phases likely needing deeper research during planning (`/gsd-plan-phase --research-phase <N>` or a spike):
- **Phase 1 (Capabilities):** discuss-phase decision, not web research — record catalogue-vs-models.dev precedence and `structured_output`-absence semantics, plus the Conflict 2 snapshot gate, before coding. (Precedence answer is already evidenced: catalogue authoritative, None-fill only.)
- **Phase 2 (Health):** small spike to lock the tolerant-parser mapping table — upstream enum vocabulary is only partially observed (literally `"outage"` unobserved in sampled JSON; reason vocabulary open-ended), breakdown rotation and `stale` semantics are upstream-controlled. Design (pass-through, unknown⇒`unknown`) is settled; the spike confirms edge values.
- **Phase 3 (Token):** preset-constant research — freeze the `interactive` triple (no ecosystem canonical found) and sanity-check `coding-cached` against console profile shapes for representative coding workloads. `default` needs no research (fetched console profiles, byte-identical rule).
- **Phase 5 (Schemas):** emitter-first audit is itself research (Pitfalls 8 calls it out); plus the one-time validator-seam decision (pydantic-only default vs dev-`jsonschema`).

Phases with standard patterns (skip research-phase):
- **Phase 4 (Free-matrix/recipes):** established patterns — typed script replacing a `jq` loop, tri-state projection copied from `privacy`, recipe shapes live-verified against consumer READMEs in Features research. Verification against artifacts is required; new research is not.
- **Phase 1 mechanics** (once decisions are recorded): `privacy_reason` copy-pattern, `settings` echo, `diff` field list — all well-trodden in-repo seams.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Context7-verified pydantic/httpx APIs executed locally on the pinned versions (2.14.3 / 0.28.1, Python 3.15.2); zero-new-deps claim grounded in repo inspection |
| Features | MEDIUM | Capability/status/quota shapes live-verified 2026-12-14 (49-model census, status payload, 20/50/100 windows, dsh 1K/44K/450 anchor); the brief's status URL, the `outage` literal, and `interactive` constants were flagged unverified — URL now cross-resolved by all four files, the other two remain gaps. Ecosystem comparisons rest on README/docs excerpts (LOW tier alone, used as contrast not pattern) |
| Architecture | HIGH | Internal integration points verified against source with line citations; live upstream shapes probed. Sub-ratings: status enum semantics MEDIUM, token-preset numbers LOW (console default is fetched, not constant) |
| Pitfalls | HIGH | Repo-grounded against named files + live fetches of both status hosts, the Go catalogue (37 models), and models.dev (49); pydantic v2 strictness via Context7 |

**Overall confidence:** HIGH for roadmap structure, stack, and phase ordering; MEDIUM on the two bounded details (`interactive` constants, literal `outage` string) which are handled by explicit in-phase freeze/pass-through rules rather than guesswork.

### Gaps to Address

- **`interactive` token triple unfrozen** (LOW confidence, no ecosystem canonical): Phase 3 must choose, publish, and emit the constants in `settings`; until then no verifier can assert its estimates.
- **Literal `"outage"` enum string unobserved** in live JSON sampled 2026-12-14 (page legend only): parser passes unknown status strings through to `unknown`, never crashes or coerces; live tests assert structure, not vocabulary. Re-probe in Phase 2 spike.
- **Snapshot-version + health-storage decisions** (Conflict 2, storage divergence): explicit `/gsd-discuss-phase 2` gate before capabilities coding, with the no-bump default and the one-bump overturn path both pre-specified above. Couples to status-cache lean (fresh-fetch default).
- **Schema validator/generation seam**: pick one (pydantic serialization-mode default recommended) at Phase 5 planning; building both is the failure mode.
- **Free-matrix `"Error"`/`"None"` sentinels**: migrate-before-freeze vs freeze-as-contract decision in Phase 4, informed by a consumer grep; must precede Phase 5.
- **PROJECT.md/brief URL correction** (`opencode.ai/api/status` → `status.opencode.ai/api/status`): required at requirements/plan time (PROJECT.md line 20); planning against the brief URL verbatim would reintroduce Pitfall 2.
- **Cron/text discrepancy**: workflow header and docs say 8-hourly, cron is every 2h — owner picks one truth in Phase 5 hygiene (Architecture assumed 2h as probed); settle before any TTL/cadence claim reaches docs.
- **Capability precedence record**: catalogue-authoritative None-fill is evidenced but must be written down as the Phase 1 decision (incl. free-tier gating applying, per the shared `_apply_filters` precedent) so a future `if not m.x` merge "simplification" doesn't silently revert it.

## Sources

### Primary (HIGH confidence)
- Repo inspection (all four files, 2026-12-14): `ingest/{models,models_dev,snapshot,catalogue,console,http,cache,artificial_analysis}.py`, `engine/{criteria,tiers,pricing,pareto,free_tier,diff}.py`, `formatters/{select,rank}.py`, `cli.py`, `cli_parser.py`, `scripts/optimizer_issue/common.py`, `.github/workflows/{run-optimizer,publish-pages,pr-ci}.yml`, `tests/live/test_contract.py`, `tests/conftest.py`, `.planning/PROJECT.md`
- Live fetch 2026-12-14: `https://models.dev/api.json` — `opencode-go`, 49 models (capability presence/types; `structured_output` absent 20/49; cross-provider census 10,102 models)
- Live fetch 2026-12-14: `https://status.opencode.ai/api/status` — 200 JSON shape, `max-age=15`, six-model breakdowns; `https://opencode.ai/api/status` — 404 HTML; `https://opencode.ai/inference/go/v1/models` — 37 models, nested `capabilities.*.supported`, MIME modalities, `structured_output` absent 14/37
- Context7 `/pydantic/pydantic` + local execution on installed 2.14.3: `model_json_schema(mode="serialization")` divergence for `"unlimited"` fields, missing `$schema` key, `extra`/strict semantics; Context7 `/encode/httpx`: `raise_for_status`, `event_hooks`, `MockTransport`

### Secondary (MEDIUM confidence)
- Official OpenCode Go docs (quota windows 5h 20% / weekly 50% Mon 00:00 UTC / monthly 100%; status-page FAQ incl. six-most-used methodology)
- Duskriver/dsh-opencode-go README (1K/44K/450 cached-coding profile; three-window quotas); s-berdia Opencode_router and soficis free-model-router READMEs (contrasts for blending/fail-open policies, not patterns to adopt); fallback-plugin READMEs (v1 `agent.<n>.fallback_models`, v2 plugin-options shapes)
- LiteLLM router docs/PRs #47267/#47765 and OpenRouter `require_parameters` (fail-open→fail-closed evolution on unknown capability); anomalyco/opencode#51362 closed not-planned 2026-10-21
- JSON Schema versioning guidance (version-in-`$id`, immutable published versions, root closure breaks additivity)

### Tertiary (LOW confidence — flagged, needs in-phase validation)
- `interactive` token-triple constants — no ecosystem canonical found in any file
- Literal `"outage"` status string and full reason vocabulary (`availability` etc. via third-party plugin docs) — legend/excerpts only; design passes unknown values through regardless
- Status origin-cache ~15s claim (third-party plugin docs) — consistent with observed `Cache-Control`, not load-bearing

---
*Research completed: 2026-12-14*
*Ready for roadmap: yes*
