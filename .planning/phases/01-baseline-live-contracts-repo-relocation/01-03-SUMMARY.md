---
phase: 01-baseline-live-contracts-repo-relocation
plan: "03"
subsystem: testing
tags: [baseline-golden, schema_version, tomllib, repo-relocation, pages]

requires:
  - phase: 01-baseline-live-contracts-repo-relocation (plan 01-01)
    provides: "renamed live fixture (tests/fixtures/live_snapshot.json) and snap_path/run_cli_json harness in tests/conftest.py; publish flags in .github/workflows/run-optimizer.yml"
provides:
  - "Offline SC4 golden (tests/test_baseline_golden.py): publish-flag select on the frozen fixture locks schema_version 1, plans [go, go-plus, go-teams], exact go tiers, the 14-key top-level set, and runtime deps exactly {httpx, pydantic}"
  - "REQ-009 relocation verified-and-closed on one-off evidence recorded below (seven checks verbatim, origin-less probe included); scripts/refresh_test_fixtures.py untouched"
affects: ["later v0.2 phases (capabilities/health/token-profiles/free-matrix/schemas prove picks and schema_version: 1 unchanged against this lock)", "deliberate fixture refreshes (fixture + golden must change together)"]

actuals:
  tokens: 669
  tasks: 2
  commits: 1
plan_head_before: d0e7038852f0bfe7dc02c8487fd38e34064f5427
plan_head_after: c0aa5db66946e4c6dd013934cddbf338a8ee7a08

tech-stack:
  added: []
  patterns: ["offline golden on frozen snap_path fixture with publish flags (never live data)", "tomllib runtime-dependency lock (name set, version specifiers ignored)", "recorded one-off relocation proof instead of a standing CI guard (ponytail/CONTEXT discretion)"]

key-files:
  created: [tests/test_baseline_golden.py]
  modified: []

key-decisions:
  - "REQ-009 relocation proof is one-off verification recorded in this SUMMARY — no standing CI guard added (CONTEXT discretion, ponytail default)"
  - "Fixture-refresh URL default stays origin-derived (fork-friendly github.io form, redirects to canonical ogmo.dev) — no hardcoded owner or canonical-domain default introduced"
  - "Baseline golden uses structural/exact-value locks (schema_version, plans order, go tiers, 14-key set, dep names) with exact code-point string equality and no normalization; refresh re-baselines only as a reviewed fixture+golden change"

patterns-established:
  - "Pattern: later phases prove SC4 by running tests/test_baseline_golden.py offline against the frozen fixture"
  - "Pattern: origin-less refresh fails loudly (SystemExit cannot-resolve) with no hardcoded fallback owner"

requirements-completed: [REQ-001, REQ-009]

coverage:
  - id: D1
    description: "Offline golden locks schema_version 1, plans order, exact go tiers (india-4/tango-free/tango-free/sierra-free), 14-key top-level set, and httpx+pydantic runtime deps on the frozen fixture"
    requirement: "REQ-001"
    verification:
      - kind: unit
        ref: "tests/test_baseline_golden.py#test_baseline_golden_tiers + test_baseline_golden_key_set_lock + test_runtime_dependencies_lock (3 passed)"
        status: pass
    human_judgment: false
  - id: D2
    description: "REQ-009 relocation verified-and-closed from the ogmodev/ogmo origin: zero old-slug hits, canonical ogmo.dev URLs, Pages html_url, origin-derived refresh URL, unchanged package identity, published schema_version, origin-less probe"
    requirement: "REQ-009"
    verification:
      - kind: manual_procedural
        ref: "seven plan verify commands recorded verbatim in the REQ-009 Evidence section below (slug grep 0 with mutation=1 reverted)"
        status: pass
    human_judgment: false

duration: 2min
completed: 2026-12-17
status: complete
---

# Phase 01 Plan 03: Baseline Golden & Relocation Verification Summary

**Offline SC4 golden locking publish-flag select tiers, schema_version 1, the 14-key shape and httpx+pydantic-only deps on the frozen fixture, plus verbatim seven-check REQ-009 proof that the ogmodev/ogmo home is canonical with unchanged package identity.**

## Performance

- **Duration:** 2 min
- **Started:** 2026-12-17T17:21:00Z
- **Completed:** 2026-12-17T17:22:00Z
- **Tasks:** 2
- **Files modified:** 1 source file created (+ this SUMMARY)

## Accomplishments
- Created `tests/test_baseline_golden.py` (3 tests): publish-flag tiers golden (`schema_version == 1`, plans `[go, go-plus, go-teams]`, go `heavy=opencode-go/india-4`, `balanced=opencode-go/tango-free`, `light=opencode-go/tango-free`, `free=opencode-go/sierra-free`, per-plan `plan`/tier-key equality, top-level tiers mirror go), exact 14-key top-level lock valid under publish flags, and a tomllib deps lock asserting dependency names exactly `{httpx, pydantic}`. Fixture consumed only via the shared `snap_path` fixture; no network fetch in the test.
- Verified-and-closed the `ogmodev/ogmo` relocation with recorded one-off evidence (below): zero pre-relocation slug hits over tracked README/docs/scripts (guard mutation-proven), canonical `ogmo.dev` URLs present, Pages serving from the new origin, origin-derived fixture refresh, unchanged package/CLI/module identity, published `schema_version` parsed from the full payload, and the origin-less empty-input edge failing loudly with no hardcoded fallback.
- No ranking, JSON-shape, dependency, fixture, or package-name changes. `scripts/refresh_test_fixtures.py` untouched (`git diff` empty) because the research-verified resolver already has no silent fallback to delete.

## Task Commits

Each task was committed atomically:

1. **Task 1: Baseline golden test (tdd="true" task on an execute-type plan; tdd_mode is false)** - `c0aa5db` (test). The golden passes immediately against the pre-existing select implementation — expected for a baseline regression lock, so there is no separate GREEN implementation commit; no RED was fabricated.
2. **Task 2: REQ-009 relocation verification (evidence-only)** - no source commit by design: all seven outputs are recorded verbatim below and `scripts/refresh_test_fixtures.py` needed no fallback-deletion edit (diff empty). Evidence lands with this SUMMARY in the plan metadata commit.

**Plan metadata:** the `docs(01-03)` commit containing this SUMMARY (see git log).

## Files Created/Modified
- `tests/test_baseline_golden.py` - offline SC4 golden: publish-flag tiers/schema_version, 14-key lock, tomllib runtime-deps lock

## REQ-009 Verification Evidence (Task 2) — verbatim outputs

Precondition (read-only, met before Task 2 work): checkout origin is `https://github.com/ogmodev/ogmo.git` and `gh` is authenticated (account active; no token recorded here per T-01-07). Resolver read first: `scripts/refresh_test_fixtures.py` lines 27–32 and 51–73 (`--url`, then `OGMO_SNAPSHOT_URL`, then origin-derived; docstring notes the derived URL may redirect to the canonical custom-domain URL).

### Check 1 — pre-relocation slug grep [HEAD=0 EXPECT==0]
Command: `git grep -n dbensmith -- README.md docs/ scripts/ > /tmp/opencode/req009-slug.txt || true; wc -l < /tmp/opencode/req009-slug.txt`
Result: `0` (file empty, 0 bytes).
Guard mutation (proves the guard can read 1): temporarily appended the slug as its own line to `README.md`, re-ran the same grep → count `1`, hit `README.md:138:dbensmith`; then reverted that one file (`git checkout -- README.md`, diff clean) and re-ran → count `0` restored.

### Check 2 — canonical URLs present; github.io only as fork/dynamic form
Command: `grep -c 'ogmo.dev/ogmo' README.md docs/how-to/consume-published-json.md`
Result:
```text
README.md:15
docs/how-to/consume-published-json.md:3
```
The `github.io` form appears only as the documented fork template (`https://<owner>.github.io/ogmo/select.json` in README.md and the consumer doc) and as the dynamic derivation in `scripts/refresh_test_fixtures.py:32` (`https://{owner}.github.io/{repo}/snapshot.json`) — never as a hardcoded owner.

### Check 3 — Pages origin
Command: `gh api repos/ogmodev/ogmo/pages --jq .html_url`
Result: `https://ogmo.dev/ogmo/`

### Check 4 — origin-derived fixture-refresh URL
Command: `uv run python -c "from scripts.refresh_test_fixtures import resolve_snapshot_url; print(resolve_snapshot_url())"`
Result: `https://ogmodev.github.io/ogmo/snapshot.json` (the github.io form derived from this checkout's `ogmodev/ogmo` origin; it redirects to the canonical `ogmo.dev` domain, as documented in the resolver docstring).

### Check 5 — package/CLI/module identity unchanged
Command: `grep -n '^name = ' pyproject.toml`
Result: `2:name = "opencode-go-model-optimizer"`
Supporting identity lines: `23:opencode-go-model-optimizer = "opencode_go_model_optimizer.cli:main"`; imported module file `…/src/opencode_go_model_optimizer/__init__.py`. Package, CLI name, and module path are unchanged.

### Check 6 — published select.json schema_version (full payload, never a truncated prefix)
Command: `curl -fsS https://ogmo.dev/ogmo/select.json | uv run python -c "import json,sys; print(json.load(sys.stdin).get('schema_version'))"`
Result: `1` (parsed from the complete JSON body; the field sits deep in the payload).

### Check 7 — origin-less probe (REQ-009 empty-input edge; in-process stub only, origin never mutated)
Command: `env -u OGMO_SNAPSHOT_URL uv run python -c "import unittest.mock as m, scripts.refresh_test_fixtures as r; print(r._pages_snapshot_url(''), r._pages_snapshot_url('not-a-github-url')); m.patch.object(r, '_git_remote_url', return_value=None).start(); print(r.resolve_snapshot_url())"`
Result: exit `1`; stdout `None None`; stderr `cannot resolve the published snapshot URL: pass --url, set OGMO_SNAPSHOT_URL, or run inside a checkout whose 'origin' remote is a github.com URL`. No fallback URL was printed — the empty/unparseable-origin edge fails loudly rather than falling back to any hardcoded owner, so no fallback-deletion edit to `scripts/refresh_test_fixtures.py` was needed (file diff empty).

### Discretion resolutions recorded (Task 2 action)
- **Relocation proof depth:** one-off verification recorded here suffices — no standing CI guard is added (CONTEXT discretion, ponytail default).
- **Fixture URL default:** the origin-derived github.io default is retained (fork-friendly; the derived URL redirects to the canonical `ogmo.dev` domain, already documented in the resolver docstring) — no hardcoded owner or canonical-domain default was introduced.

## Decisions Made
- One-off REQ-009 proof (no standing guard) and origin-derived URL default retained — both recorded above per CONTEXT discretion; execution did not re-decide them.
- Golden lives offline on the frozen fixture with publish flags; exact code-point string equality, no key-length assertions (REQ-009 encoding edge resolved as the backstop truth in the plan).

## Deviations from Plan

None - plan executed exactly as written. No Rule 1–4 auto-fixes were needed: the golden passed on first run against current code, and the origin-less probe found the research-verified loud failure (no silent fallback to delete), so `scripts/refresh_test_fixtures.py` is unused-modified as the plan anticipated.

**Total deviations:** 0
**Impact on plan:** None. Git diff for this plan shows only `tests/test_baseline_golden.py` added (plus this SUMMARY) — the plan's expected path.

## Issues Encountered
- **Pre-existing repo-wide format gate (out of scope, not introduced here):** `uv run ruff format --check .` reports "2 files would be reformatted, 101 files already formatted" — only the two planning docs `.planning/phases/01-baseline-live-contracts-repo-relocation/01-PATTERNS.md` and `01-RESEARCH.md` (embedded code blocks; already logged in this phase's `deferred-items.md` during plan 01-01 and dispositioned for the pre-merge gate). Per dispatch note, planning docs outside this plan's `files_modified` were not reformatted. Scoped gate passes: `uv run ruff format --check tests/test_baseline_golden.py` → already formatted. Full verification here: `uv run pytest tests/test_baseline_golden.py -q` → 3 passed; `uv run pytest -q` → 414 passed, 13 skipped; `uv run ruff check` → clean; tomllib deps probe → `['httpx>=0.28.1,<1', 'pydantic>=2.12.0,<3']`.
- Pre-existing untracked `.planning/research/.cache/` and `.planning/state.json` were present before execution and left untouched.
- No stubs found in the created file (scan for TODO/FIXME/placeholder/empty-value patterns: clean); no skipped tests introduced.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- SC4 baseline is frozen offline: later v0.2 phases can prove picks/`schema_version: 1` unchanged, and any future key removal or runtime-dependency addition fails `tests/test_baseline_golden.py` first.
- REQ-009 is closed on recorded evidence from the `ogmodev/ogmo` origin; package/CLI/module identity confirmed unchanged.
- Outstanding pre-existing item for the pre-merge gate (not this plan): format the two planning markdown files in `deferred-items.md` or accept the branch format-step failure until merge.

---
*Phase: 01-baseline-live-contracts-repo-relocation*
*Completed: 2026-12-17*

## Self-Check: PASSED

Claimed file exists (`tests/test_baseline_golden.py` FOUND); commit `c0aa5db` is an ancestor of HEAD (FOUND); measured commits before==1 via the plan ledger (`d0e7038..HEAD`); `scripts/refresh_test_fixtures.py` diff empty; origin unchanged after the in-process probe.
