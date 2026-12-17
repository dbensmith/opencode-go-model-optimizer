# Roadmap: OpenCode Go Model Optimizer

## Overview

Milestone **v0.2 Control Plane & Ecosystem Signals** hardens the already-validated published-JSON control plane without changing how models are ranked. Phase 1 first locks the live-contract CI baseline and completes the move to the `ogmodev/ogmo` home, so every later phase builds on a trustworthy scheduled pipeline. Capabilities land before their fail-closed gates, health metadata lands as a deliberately separate signal, and the v1 JSON Schemas freeze last — after every additive field they must describe has landed.

Binding invariants for the whole milestone:

- Pareto over Artificial Analysis quality vs quota burn remains the **only** paid ranking method; the free tier still uses release recency. Health and capabilities are never blended into scores.
- Published JSON stays additive under `schema_version: 1` — no key removals or renames without owner sign-off.
- Capability/privacy gates **fail closed** on unknown (`null` ⇒ excluded with a named reason); health filters **fail open-but-labelled** on unknown (published as `unknown`, never penalized, never able to empty a tier).
- Zero new runtime dependencies: stdlib + pinned pydantic/httpx only (`pyproject.toml` runtime deps unchanged).
- Canonical OpenCode status source is `GET https://status.opencode.ai/api/status` (unauthenticated). The brief's `opencode.ai/api/status` host returns 404 HTML and must never be coded against.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: Baseline — Live Contracts & Repo Relocation** - Scheduled live tests hardened and every URL moved to `ogmodev/ogmo`, with last-good publishes preserved on failure
- [ ] **Phase 2: Capabilities End-to-End** - Tri-state model capabilities everywhere, with fail-closed `--require-*` gates
- [ ] **Phase 3: Status / Health End-to-End** - Orthogonal non-scoring `health` metadata from the canonical status feed, with opt-in outage/degraded filters
- [ ] **Phase 4: Token Profiles & requests_per_week** - Named `--token-profile` presets plus weekly headroom counts, Pareto ranking untouched
- [ ] **Phase 5: Free-Matrix ZDR Fields & Consumer Recipes** - Clean per-model ZDR fields from a typed builder, plus verified copy-paste `jq` recipes
- [ ] **Phase 6: Frozen v1 Schemas** - Published immutable v1 schemas validated in CI before publish, frozen after all additive v0.2 fields land

## Phase Details

### Phase 1: Baseline — Live Contracts & Repo Relocation
**Goal**: The scheduled optimizer proves live contracts against the new `ogmodev/ogmo` home, transient AA failures stay neutral, and a failed run never replaces the last-good published JSON.
**Depends on**: Nothing (first phase)
**Requirements**: REQ-001, REQ-009
**Success Criteria** (what must be TRUE):
  1. The scheduled `run-optimizer.yml` run executes `OCGO_LIVE=1 uv run pytest tests/live -m live` in its `live-tests` job; live failures surface in the job summary, and `uv run ruff check` plus `uv run pytest` both exit 0 with zero regressions.
  2. A transient AA outage still exits `4` and is handled neutrally (dedicated neutral PR check, not a real failure), while a real failure exits `1`; in both cases the previously published `select.json` remains the served/deployable artifact — no failed run replaces the last-good deploy.
  3. Relocation verified-and-closed (bulk landed on main via PR #109, `826ba81`): canonical published URLs in `README.md` and `docs/` consumer examples are `https://ogmo.dev/ogmo/…` (the `<owner>.github.io/<repo>` form appears only as a fork/dynamic template), a grep for `dbensmith` over tracked `README.md`/`docs/`/`scripts/` surfaces returns zero hits, and Pages deploy plus origin-derived fixture refresh (`scripts/refresh_test_fixtures.py`, no hardcoded `SNAPSHOT_URL`) succeed from the new origin. The Python package, CLI name, and `opencode_go_model_optimizer` module path are unchanged.
  4. Baseline JSON invariants hold before any later phase adds fields: `select.json` still carries `schema_version: 1`, paid-tier picks on the fixture snapshot are unchanged from the pre-v0.2 baseline (Pareto-only ranking), and no new runtime dependency appears in `pyproject.toml`.
**Plans**: 2/3 plans executed

Plans:
**Wave 1**
- [x] 01-01-PLAN.md — Tracer: hardened live-tests job (job-level continue-on-error, one retry, trimmed -rf summary, artifact, outputs) wired to the generalized monitor + monitor-live job; V0 D-08 smoke gates the Pattern 6 fallback (REQ-001)
- [x] 01-03-PLAN.md — Baseline golden test (SC4 lock) + recorded REQ-009 relocation verification (REQ-001, REQ-009)

**Wave 2** *(blocked on Wave 1 completion)*
- [ ] 01-02-PLAN.md — Conditional Pattern 6 publish decoupling (only if V0 fails) + two-dispatch single-issue/recovery/push-no-op smoke (REQ-001)

### Phase 2: Capabilities End-to-End
**Goal**: Every model carries tri-state capability metadata that consumers can gate on, and `--require-vision` / `--require-tools` / `--require-reasoning` exclude any model whose required capability is not proven true. Entry gate: the discuss-phase decision on snapshot version is recorded before coding — the snapshot stays `SNAPSHOT_SCHEMA_VERSION=4` by default, and only an explicit gate ruling overturns to v5 (with a v4→v5 default-fill migration, defined together with the health shape) — silence is not an option.
**Depends on**: Phase 1
**Requirements**: REQ-002, REQ-003
**Success Criteria** (what must be TRUE):
  1. Snapshots, `models.json`, and `select.json` `explanations.<tier>` contain `vision`, `tool_calling`, `reasoning`, and `structured_output` keys whose values are only `true`, `false`, or `null`; a capability absent upstream is `null`, never coerced to `false`, and `vision` is true only when an `image` input modality is present (not merely `attachment`). Any published `max_output` equals the existing `limit.output` value, with no second stored copy.
  2. With `--require-vision`, `--require-tools`, or `--require-reasoning` set, a model whose capability is `false`, `null`, or missing is excluded from the pick and appears in `excluded[].reasons` with a named capability reason; the active flags are echoed in `settings`. With no flag set, capability data alone excludes nothing.
  3. The same fail-closed gates apply inside the free pool (a free pick lacking a required capability is excluded with the same named reason), and `--prefer` cannot bypass them.
  4. Catalogue values win per field: on the recorded-shape fixture where the catalogue says `supported: false` and models.dev says true for the same field, the emitted capability stays `false`; models.dev only fills fields the catalogue leaves unknown.
  5. `diff` across the milestone boundary loads the pre-capabilities snapshot additively (capabilities read as `null` → `true`/`false`) without a version rejection under the default stay-on-v4 gate outcome; snapshot payloads still validate against the active `SNAPSHOT_SCHEMA_VERSION`.
**Plans**: TBD

### Phase 3: Status / Health End-to-End
**Goal**: Consumers see orthogonal, non-scoring `health` metadata for monitored models and an honest `unknown` for everything else, can opt in to excluding outage/degraded models, and a status outage can never break selection, ranking, or exit codes. May overlap Phase 2 implementation once both rest on the Phase 1 baseline and the Phase 2 discuss gate has recorded the snapshot/health-storage decisions — those recorded decisions, not completion of all Phase 2 work, are the entry condition.
**Depends on**: Phase 1, Phase 2
**Requirements**: REQ-004, REQ-005
**Success Criteria** (what must be TRUE):
  1. `models.json` and `select.json` `explanations.<tier>` carry additive `health` objects with `state`, `degraded_windows_7d`, `outage_windows_7d`, `observed_ttft_s`, `observed_tps`, `fetched_at`, and a scope label; `select.json` still carries `schema_version: 1`. A model absent from the status breakdowns maps to `state: "unknown"` and is never penalized or inferred from its name.
  2. The status source is exactly unauthenticated `GET https://status.opencode.ai/api/status`: with the feed forced to 404/HTML, 5xx, or timeout (mock transport), ingestion degrades to `status_source: "unavailable"` with health unknown, the snapshot and optimizer still succeed, exit codes `1`/`4` are unaffected, and no request carries an AA credential header.
  3. `--exclude-outage` excludes models whose health state is outage and `--exclude-degraded` excludes degraded and outage models, each recorded in `excluded[].reasons`; a model with `state: "unknown"` passes both flags (fail-open-but-labelled), so killing the status feed cannot empty a tier.
  4. Pareto invariant: permuting or removing all health data from the fixture snapshot produces identical tiers, BPE task/rank outputs, and paid picks except for the health metadata itself; status `observed_tps` never appears in the AA `speed_tps` ranking input.
  5. Health mapping is exact-id against the `go` component breakdown only — a catalogue id that appears solely under another component (or only as a near-match name) resolves to `unknown`, never to that component's state.
**Plans**: TBD

### Phase 4: Token Profiles & requests_per_week
**Goal**: Users can recompute quota headroom for coding and interactive token mixes at selection time, see weekly headroom counts everywhere the other windows appear, and get byte-identical output to today when they change nothing.
**Depends on**: Phase 3
**Requirements**: REQ-006
**Success Criteria** (what must be TRUE):
  1. `--token-profile` accepts exactly `default`, `coding-cached`, and `interactive`; absent flag and `default` both reproduce the pre-phase console estimates byte-identically on the golden fixture, `coding-cached` resolves to the 1K input / 44K cache-read / 450 output triple, and `interactive` resolves to the triple frozen and published during this phase. `settings` echoes the preset name and resolved triple under a key distinct from the AA `--profile`.
  2. An unknown `--token-profile` value is rejected by the CLI parser with a non-zero exit before any selection work runs.
  3. `requests_per_week` appears alongside `requests_per_5h` and `requests_per_month` in both `select.json` and `rank.json`, equals 50% of the monthly allowance, and renders an unlimited allowance as the string `"unlimited"` (valid JSON, never a raw `Infinity` token).
  4. Presets recompute at selection time only: the same backlog re-estimated from an offline `--snapshot` with `--token-profile coding-cached` yields the new estimates without any re-fetch, and on `default` the fixture tiers are exactly the Phase 3 baseline tiers (Pareto method untouched).
**Plans**: TBD

### Phase 5: Free-Matrix ZDR Fields & Consumer Recipes
**Goal**: Free-matrix consumers read clean per-model ZDR eligibility from a typed builder instead of a workflow `jq` loop, and can copy verified `jq` recipes that turn published picks into OpenCode agent/fallback configurations.
**Depends on**: Phase 4
**Requirements**: REQ-008
**Success Criteria** (what must be TRUE):
  1. `free-matrix.json` stays a bare JSON array; every row — including failure rows — carries `model_id`, `zdr_eligible`, `trains_on_data`, `retention_days`, and `limited_regions`, with unknown ZDR eligibility as `null`, never coerced to `true`/`false` and never dropped. The rows are produced by a typed Python builder and the `jq` loop is gone from `run-optimizer.yml`.
  2. No ZDR field in any row contains the string sentinels `"Error"` or `"None"`; failure rows expose the same keys with `null` values.
  3. Each `docs/` recipe runs verbatim with `jq` against the fixture/published `free-matrix.json` and `select.json`: the agent `fallback_models` chain recipe lists the primary model first followed by its fallbacks in order, and the ZDR-only recipe (`select(.zdr_eligible == true)`) returns only rows proven ZDR-eligible.
  4. The named OpenCode v2 plugin-options recipe form and the v1 `agent` config form both produce parseable config output from the same published `select.json` tiers, demonstrated against fixture artifacts.
**Plans**: TBD

### Phase 6: Frozen v1 Schemas
**Goal**: Consumers can validate every published payload against immutable, versioned v1 schemas, and a payload that breaks the v1 contract fails CI before publish — never replacing the last-good deploy — while the live-contract discipline from Phase 1 stays transient-neutral.
**Depends on**: Phase 5
**Requirements**: REQ-007
**Success Criteria** (what must be TRUE):
  1. `schemas/select.v1.schema.json`, `schemas/models.v1.schema.json`, and `schemas/free-matrix.v1.schema.json` are published alongside the data artifacts; each declares Draft 2020-12 via `$schema` with a versioned `$id`, keeps its root open (no root `additionalProperties: false`), and carries `required[]` entries that fail validation when a contract key is missing. Schemas are generated in Pydantic serialization mode, so `"unlimited"` string unions validate as published.
  2. CI validates real emitter output before publish: regenerating the schemas from the emitter models produces zero diff (drift test passes), fixture and scheduled-live payloads validate clean, and a deliberately broken payload (removed required key) fails validation with a non-zero exit inside `optimize` before artifact upload — the last-good deploy stays served and the failure is never reported as neutral exit `4`.
  3. Real payloads containing every additive v0.2 field — capabilities, `health`, `requests_per_week`, and the free-matrix ZDR fields — validate against the frozen v1 schemas, `select.json` still carries `schema_version: 1`, and a key-set diff against the pre-v0.2 fixture shows zero removed or renamed keys.
  4. The validator is dev/CI-only: `pyproject.toml` gains no new runtime dependency, and `uv run ruff check` plus the full offline `uv run pytest` suite pass at phase end.
**Plans**: TBD

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6.
One sanctioned overlap: Phase 3 may run in parallel with Phase 2 after the Phase 1 baseline, once the Phase 2 discuss gate has recorded the snapshot-version and health-storage decisions (see Phase 3 goal). Frozen schemas (Phase 6) are last by definition — freezing earlier would guarantee an immediate v2.

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Baseline — Live Contracts & Repo Relocation | 2/3 | In Progress | - |
| 2. Capabilities End-to-End | 0/TBD | Not started | - |
| 3. Status / Health End-to-End | 0/TBD | Not started | - |
| 4. Token Profiles & requests_per_week | 0/TBD | Not started | - |
| 5. Free-Matrix ZDR Fields & Consumer Recipes | 0/TBD | Not started | - |
| 6. Frozen v1 Schemas | 0/TBD | Not started | - |
