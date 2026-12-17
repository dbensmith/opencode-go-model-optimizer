# Requirements: OpenCode Go Model Optimizer (ogmo)

**Defined:** 2026-12-14
**Milestone:** v0.2 Control Plane & Ecosystem Signals
**Repository:** `github.com/ogmodev/ogmo` (moved from `dbensmith/opencode-go-model-optimizer`; Python package/CLI name `opencode-go-model-optimizer` unchanged)
**Core Value:** Accurate Pareto tier selections at a stable public JSON endpoint, with transparent provenance and an honest warning whenever the intelligence behind the picks is stale.

Research basis: `.planning/research/SUMMARY.md` (STACK/FEATURES/ARCHITECTURE/PITFALLS, committed `a2402e6`). Corrections applied from research: canonical status URL is `https://status.opencode.ai/api/status` (brief's `opencode.ai/api/status` live-verified 404); snapshot stays `SNAPSHOT_SCHEMA_VERSION=4` by default (bump decision gated to Phase 2 discuss); `max_output` single-sourced from existing `limit.output`.

## v0.2 Requirements

### CI & Live Contracts

- [x] **REQ-001**: Scheduled `run-optimizer.yml` executes `OCGO_LIVE=1 uv run pytest tests/live -m live` (the `live-tests` job exists — verify/harden it): failures surface in the job summary, transient AA exit `4` is handled neutrally, and a failed run never replaces the last-good Pages deploy. `uv run ruff check` and `uv run pytest` pass with zero regressions.
- [x] **REQ-009**: Verify-and-close the `ogmodev/ogmo` relocation (bulk completed on main by PR #109, `826ba81`): canonical published URLs are `https://ogmo.dev/ogmo/…` (`<owner>.github.io/<repo>` remains only as a fork/dynamic template); confirm zero `dbensmith` refs in tracked `README.md`/`docs/`/`scripts/` surfaces, Pages deploy succeeds from the new origin, and fixture refresh works via the origin-derived URL (`scripts/refresh_test_fixtures.py`, no hardcoded `SNAPSHOT_URL`). Python package/CLI/module names remain unchanged.

### Capabilities

- [ ] **REQ-002**: Normalized tri-state model capabilities (`vision`, `tool_calling`, `reasoning`, `structured_output`) sourced from the catalogue (authoritative) and models.dev, merged without overwriting known values with unknowns; absent upstream ⇒ `null`, never coerced to `false` (vision = `image` in input modalities, not mere `attachment`); `max_output` single-sourced from existing `limit.output` (formatter alias permitted, no duplicate storage). Emitted additively in snapshots, `models.json`, and `select.json` `explanations.<tier>`; snapshot remains v4 unless the Phase 2 discuss gate explicitly overturns to v5 with migration.
- [ ] **REQ-003**: Fail-closed CLI filters `--require-vision`, `--require-tools`, `--require-reasoning` in `engine/criteria.py` (default `False`; missing/`null` capability data fails closed when a flag is set, mirroring `--require-zdr`), wired into both filter paths (`tiers._apply_filters` and `criteria.exclusion_reasons`) with rejections recorded in `excluded[].reasons`.

### Health Status (orthogonal, non-scoring)

- [ ] **REQ-004**: New `ingest/status.py` fetches `GET https://status.opencode.ai/api/status` (unauthenticated; strict-content-type, tolerant Pydantic parsing with pass-through state enum; short-TTL/fresh-fetch per Phase 3 discuss) and degrades gracefully to `status_source: "unavailable"` on any error — Pareto scores and exit codes (1/4) unaffected, no credentials ever sent. Additive `health` metadata (`state`, `degraded_windows_7d`, `outage_windows_7d`, `observed_ttft_s`, `observed_tps`, `fetched_at`, scope label) attached in `models.json` and `select.json` `explanations.<tier>`; unmonitored models (status covers only ~6 followed models per service) map to `state: "unknown"`, never penalized. Status `tps` must never merge with AA `speed_tps`.
- [ ] **REQ-005**: Opt-in `--exclude-outage` and `--exclude-degraded` CLI filters exclude matching models with clear `excluded[].reasons`; unknown health passes (fail-open-but-labelled, deliberately unlike capability gates) so a status outage cannot empty every tier. BPE ranking math unchanged.

### Token Profiles & Headroom

- [ ] **REQ-006**: Named `--token-profile` presets (`default`, `coding-cached`, `interactive`) in `engine/pricing.py` as a selection-time recompute (Pareto untouched); `default` byte-identical to current console estimates (golden regression test), `coding-cached` anchored on the verified ~1K input / 44K cache-read / 450 output profile, `interactive` constants frozen during Phase 4. `requests_per_week` (50% monthly allowance; already computed and emitted by `diff`) emitted alongside `requests_per_5h` and `requests_per_month` in `select.json` and `rank.json`.

### Schemas & Consumer Surface

- [ ] **REQ-007**: Published v1 JSON Schemas (`schemas/select.v1.schema.json`, `schemas/models.v1.schema.json`, `schemas/free-matrix.v1.schema.json`) generated with Pydantic serialization-mode (`model_json_schema(mode="serialization")`, Draft 2020-12 `$schema`/versioned `$id` injected), published to GitHub Pages, and validated in CI against fixture/live outputs (regeneration drift-test + payload validation; validator is dev/CI-only). Frozen last, after all additive v0.2 fields land; zero breaking key removals enforced. Open roots with `required[]` teeth — no root `additionalProperties: false`.
- [ ] **REQ-008**: `free-matrix.json` exposes clean per-model ZDR eligibility fields (`zdr_eligible`, `trains_on_data`, `retention_days`, `limited_regions`) via a typed Python builder replacing the `jq` loop in `run-optimizer.yml`; verified copy-paste `jq` recipes in `docs/` mapping `select.json` tiers/fallbacks to OpenCode v2 `agent` configs and `opencode-fallback` chains.

## Future Requirements (v0.3)

Deferred to future release. Tracked but not in the v0.2 roadmap.

- **REQ-101**: Opt-in `--calibrate-from-quota [path]` reading `slkiser/opencode-quota` exports (`$XDG_CACHE_HOME/opencode/quota-export.json`) to derive observed token ratios — gated on verifying token-split fields exist upstream.
- **REQ-102**: Upstream feed alignment — publish a static CI-generated compatibility feed (in `scripts/`/Pages, outside core `src/`) or submit upstream PRs to `s-berdia/Opencode_router` and `soficis/opencode-free-model-router` to consume our published endpoints natively.
- **REQ-103**: Thin runtime consumer plugin in a separate repo (`opencode-go-model-optimizer-plugin`), TypeScript/OpenCode v2, zero scoring logic — only if REQ-102 leaves fail-closed ZDR gaps.

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Blending uptime/latency/health into BPE scores, or heuristic/name-pattern fallbacks | Pareto (AA quality vs quota burn) is the only ranking method; health is orthogonal metadata/filter only |
| Mutating `opencode.jsonc`, generating consumer configs, or installing plugins from `src/opencode_go_model_optimizer/` | Engine is consumer-agnostic; consumers read the published JSON (`anomalyco/opencode#51362` closed not-planned upstream) |
| Renaming the Python package/CLI/module (`opencode-go-model-optimizer` / `opencode_go_model_optimizer`) | 2026-12-14 move changed only the GitHub org/repo slug (`ogmodev/ogmo`); package rename would be a breaking change needing separate sign-off |
| TUI/Desktop quota meters or dashboards | `slkiser/opencode-quota` owns that surface |
| Prompt-injected LLM routing protocols | `marco-jardim/opencode-model-router` operates at a different layer |
| New runtime dependencies | Zero-new-deps invariant (research STACK: everything maps to stdlib + httpx + pydantic) |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| REQ-001 | Phase 1 | Complete |
| REQ-009 | Phase 1 | Complete |
| REQ-002 | Phase 2 | Pending |
| REQ-003 | Phase 2 | Pending |
| REQ-004 | Phase 3 | Pending |
| REQ-005 | Phase 3 | Pending |
| REQ-006 | Phase 4 | Pending |
| REQ-008 | Phase 5 | Pending |
| REQ-007 | Phase 6 | Pending |

**Coverage:**
- v0.2 requirements: 9 total
- Mapped to phases: 9 ✓
- Unmapped: 0 ✓

---
*Requirements defined: 2026-12-14*
*Last updated: 2026-12-14 after v0.2 roadmap creation (traceability finalized: 6 phases, 9/9 mapped; includes repo relocation to ogmodev/ogmo)*
