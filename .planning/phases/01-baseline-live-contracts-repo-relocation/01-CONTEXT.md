# Phase 1: Baseline — Live Contracts & Repo Relocation - Context

**Gathered:** 2026-12-17
**Status:** Ready for planning

<domain>
## Phase Boundary

The scheduled `run-optimizer.yml` run proves live contracts against the new `ogmodev/ogmo` home, transient AA failures stay neutral, and a failed run never replaces the last-good published JSON — locking the trustworthy baseline every later v0.2 phase (capabilities, health, token profiles, free-matrix, frozen schemas) builds on. Covers REQ-001 (scheduled live contract tests) and REQ-009 (verify-and-close the `ogmodev/ogmo` relocation). Nothing in this phase changes ranking, published JSON shape, or runtime dependencies: Pareto-only, additive `schema_version: 1`, zero new runtime deps are already-validated invariants carried forward, not open questions.

</domain>

<decisions>
## Implementation Decisions

### Live-failure severity (scheduled run)

- **D-01:** A live contract failure **fails the `live-tests` job** (remove the step-level `continue-on-error: true` behaviour as the failure-swallowing mechanism) but does **not** block `optimize` or publishing. `optimize` stays independent (`needs: test` only); the last-good Pages deploy is untouched until the contract is fixed. Replaces today's visible-but-green-only warning.
- **D-02:** A failing live-tests job also **opens/updates a single tracked GitHub issue** while the failure persists and **closes it with a comment on recovery** — same lifecycle as the existing `aa-failure` issue (`scripts/aa_failure_issue.py` + `monitor-aa` job). One issue, updated in place, never one-per-run.
- **D-03:** The live-tests step gets **one in-job retry**: re-run `pytest tests/live` once on failure; only a second failure fails the job / opens the issue. Absorbs transient upstream blips (network, 5xx) that are indistinguishable from a real contract break; issue lifecycle closes on recovery.
- **D-04:** Failure signal content: the **step summary gets the trimmed failure list** (failed test names + short assertion errors, scannable); the **full `out/live-tests.txt` log uploads as a job artifact**; the tracked issue links the run and lists the failing tests.

### Live job scope & coupling

- **D-05:** The scheduled job runs **exactly** `OCGO_LIVE=1 uv run pytest tests/live -m live` (REQ-001 verbatim). The browser-gated console-hydration test (`OCGO_BROWSER=1` + Playwright, `tests/live/test_console_hydration.py`) is **not** added to the schedule — no Playwright install, no new dev-dependency surface in CI. — **Reversibility:** reversible — adding the browser check later is an additive CI step.
- **D-06:** Triggers unchanged: `live-tests` stays piggybacked inside `run-optimizer.yml` on **schedule (`0 */2 * * *`) or `workflow_dispatch`**. No separate workflow file, no independent cron. Manual dispatch remains a free on-demand live check.
- **D-07:** The live-failure issue logic goes into a **generalized monitor script**: generalize `scripts/aa_failure_issue.py` into one parameterized monitor serving both `aa-failure` and the new live-contract issue (user choice over a separate new script). The existing offline suite (`tests/test_aa_failure_issue.py`) is the guardrail: aa-failure behaviour must stay identical apart from parameterization. — **Reversibility:** costly — the generalization touches the validated aa-failure path; undoing means re-splitting the script and re-verifying both monitors.
- **D-08:** Decouple the red live check from publishing with **job-level `continue-on-error` on the `live-tests` job** (ponytail one-line move from step level): a failed live-tests job must still render as a failed check, while the Run Optimizer workflow conclusion stays `success` so the existing `publish-pages.yml` gate (`workflow_run.conclusion == 'success'`) still deploys that cycle's `optimize` output. `publish-pages.yml` should not need changes. **Researcher/planner MUST empirically verify** that a job-level `continue-on-error` failure (a) renders the check red and (b) leaves the workflow conclusion green; the fallback if either fails is decoupling inside `publish-pages.yml` by checking the `optimize` job's own conclusion for the run id.

### Ponytail lens (phase-wide steering)

- User steering for this phase, confirmed twice: **ponytail-minimal** — shortest diff that satisfies the requirement, no speculative machinery, no new files/deps/abstractions beyond what the decision needs. When a hardened option and a minimal option both satisfy a success criterion, prefer the minimal one; escalate only on verified failure (see D-08 fallback).

### the agent's Discretion

Two gray areas were identified but **not selected** for discussion; downstream agents decide within these bounds:

- **Relocation proof depth (REQ-009):** spot-check during discuss already confirmed `git grep dbensmith` over tracked `README.md`/`docs/`/`scripts/` returns zero hits and canonical `https://ogmo.dev/ogmo/…` URLs are in place. Agent decides: one-off verification (grep + Pages deploy check + fixture refresh from new origin in the phase PR) vs a standing CI guard. Ponytail default: one-off verification unless the planner finds a near-free standing check.
- **Fixture-refresh URL default:** `scripts/refresh_test_fixtures.py` already derives the snapshot URL from `origin` (`_pages_snapshot_url` → `https://<owner>.github.io/<repo>/snapshot.json`, overridable via `OGMO_SNAPSHOT_URL`). Agent decides whether the canonical `ogmo.dev` form should become a default for this repo or the fork-friendly derivation stays (with the redirect documented). No hardcoded owner string either way.
- **Baseline freeze method (success criterion 4):** how later phases prove "paid-tier picks unchanged, `schema_version: 1`" despite live catalogue drift — golden test on the renamed fixture (`tests/fixtures/live_snapshot.json`) tiers, a key-set/`schema_version` lock on published `select.json`, or both; plus where the golden lives and how it is refreshed (`scripts/refresh_test_fixtures.py` rename map). Agent/planner decides; must not require fake catalogue stability.
- Small mechanics left to planner: issue label name (suggest `live-contract-failure`), how the trimmed failure list is extracted (e.g. pytest short-summary `-rf` vs parsing `out/live-tests.txt`), exact retry shell shape, artifact name/retention for the live log.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope & requirements
- `.planning/ROADMAP.md` — Phase 1 goal + 4 success criteria; binding milestone invariants (Pareto-only, additive `schema_version: 1`, fail-closed privacy vs fail-open health, zero new runtime deps, canonical status URL correction)
- `.planning/REQUIREMENTS.md` — REQ-001 and REQ-009 verbatim (this phase's requirements); REQ-002 note that snapshot stays v4 unless Phase 2 discuss gate overturns
- `.planning/PROJECT.md` — validated behaviour this phase must not regress (exit `4` semantics, publish-only-on-success, stale-if-error `aa_stale`, one `aa-failure` issue, all-models auditability); Key Decisions table

### Research basis
- `.planning/research/SUMMARY.md` — STACK/FEATURES/ARCHITECTURE/PITFALLS synthesis behind the roadmap (committed `a2402e6`); corrections incl. canonical status URL and snapshot-v4 default
- `.planning/research/STACK.md` — zero-new-deps stack (stdlib + httpx + pydantic)
- `.planning/research/ARCHITECTURE.md` — pipeline shape the baseline locks
- `.planning/research/PITFALLS.md` — known failure modes to keep the baseline honest about

### Workflows (the surfaces this phase changes)
- `.github/workflows/run-optimizer.yml` — `live-tests` job (lines 67–97: schedule/manual only, step `continue-on-error: true`, tees `out/live-tests.txt` to `$GITHUB_STEP_SUMMARY`, `::warning::` on failure); `test` → `ci.yml`; `optimize` (`needs: test`, uploads `docs-site` only on `optimizer_status == 0`); `monitor-aa` (`always()` on main, runs `scripts/aa_failure_issue.py`)
- `.github/workflows/publish-pages.yml` — deploys only when Run Optimizer `workflow_run.conclusion == 'success'` (the gate D-08 must preserve); manual dispatch redeploys latest successful run
- `.github/workflows/pr-ci.yml` — PR-side live-fetch + Pareto check (`scripts/pareto_check.py`); exit `4` neutral here, failure on main — do not disturb
- `.github/workflows/ci.yml` — reusable offline gate (`ruff format --check`, `ruff check`, `pytest --cov`, `uv build`, all `continue-on-error` steps + final fail step); invoked by both `run-optimizer.yml` (`test` job) and PR CI

### Live tests & scripts
- `tests/live/test_contract.py` — the `-m live` contract suite (privacy table, per-plan allowances in `excluded[].reasons`, unmatched-model tolerance `MAX_UNMATCHED = 2` with warnings, multipliers, paid tiers per plan, source provenance); `test_select_yields_paid_tiers` already skips cleanly when no AA data — relevant to retry/failure semantics
- `tests/live/conftest.py` — `OCGO_LIVE=1` gate (skips otherwise); session fixtures `live_docs`, `live_snapshot` (AA key stripped — key-less live run)
- `tests/live/test_console_hydration.py` — browser-gated (`OCGO_BROWSER=1`) console verification; explicitly out of the scheduled run per D-05
- `scripts/aa_failure_issue.py` — the issue-monitor pattern to generalize (D-07); driven by `monitor-aa` env (`BENCHMARK_SOURCE`/`BENCHMARK_ERROR`/…)
- `tests/test_aa_failure_issue.py` — offline guardrail tests for D-07 generalization
- `scripts/pareto_check.py` — exit `4` → neutral check-run reporting on PRs; pattern reference for neutral-vs-failure reporting
- `scripts/refresh_test_fixtures.py` — origin-derived snapshot URL (`_pages_snapshot_url`, `OGMO_SNAPSHOT_URL` precedence in `resolve_snapshot_url`), NATO-alphabet rename map for `tests/fixtures/live_snapshot.json`; REQ-009 fixture-refresh surface
- `pyproject.toml` — runtime deps are exactly `httpx>=0.28.1,<1` + `pydantic>=2.12.0,<3` (zero-new-deps invariant); `live`/`browser` pytest markers defined here

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `live-tests` job in `.github/workflows/run-optimizer.yml`: already runs the exact REQ-001 command on schedule/manual, tees output, writes step summary — Phase 1 hardens this job in place rather than adding a new one (D-06)
- `tests/live/` suite + `OCGO_LIVE` gating in `tests/live/conftest.py`: the contract checks already exist; no new live tests are required by REQ-001 (verify/harden, not author)
- `scripts/aa_failure_issue.py` + `monitor-aa` job + `tests/test_aa_failure_issue.py`: the open/update/close single-issue lifecycle to generalize (D-07)
- `scripts/pareto_check.py`: precedent for reporting transient upstream failure as neutral-but-visible, never as silent success
- `scripts/refresh_test_fixtures.py::resolve_snapshot_url`: already origin-derived with env override — REQ-009's "no hardcoded `SNAPSHOT_URL`" is structurally satisfied; verification is the remaining work

### Established Patterns
- Step-level `continue-on-error: true` + tee-to-file + final fail step (see `ci.yml`): failures are collected, summarized to `$GITHUB_STEP_SUMMARY`, and only failed at an explicit gate step — the live-tests hardening follows this house pattern (D-03/D-04/D-08)
- Publish-only-on-success is structural, not advisory: artifact upload gated on `optimizer_status == 0` in `run-optimizer.yml`, deploy gated on workflow conclusion in `publish-pages.yml`. Any severity change must be checked against both gates (the D-08 catch)
- Fixed-prefix AA cache keys (no `hashFiles`), cache-first PR runs with live fallback, live scheduled fetches — validated; Phase 1 must not regress. Exit `4` = transient AA outage, exit `1` = real failure (validated contract)

### Integration Points
- `.github/workflows/run-optimizer.yml` — `live-tests` job definition (continue-on-error placement, retry, summary trimming, log artifact upload) and the generalized monitor invocation alongside `monitor-aa`
- `.github/workflows/publish-pages.yml` — only touched if D-08 verification fails (fallback: per-job conclusion check)
- `scripts/aa_failure_issue.py` — generalization point for the live-contract issue (env-driven, `gh` calls, offline-testable)
- `tests/fixtures/live_snapshot.json` + `scripts/refresh_test_fixtures.py` — baseline-freeze fixture for success criterion 4 (method at agent discretion)

</code_context>

<specifics>
## Specific Ideas

- **Ponytail-minimal** is the user's explicit steering for Phase 1 (stated twice as free-text answers, then confirmed): shortest diff, reuse existing jobs/scripts/patterns, verify before building machinery. D-05, D-06, and D-08 are direct applications.
- Live spot-checks performed during discuss (planner still owns formal verification): `git grep dbensmith` over tracked `README.md`/`docs/`/`scripts/` → zero hits; canonical `https://ogmo.dev/ogmo/…` URLs present in `README.md` and `docs/how-to/consume-published-json.md`; `<owner>.github.io/ogmo` appears only as the documented fork template; runtime deps confirmed as `httpx` + `pydantic` only.
- The publish-gate catch (a red `live-tests` job would otherwise fail the whole workflow conclusion and block `publish-pages.yml`) was surfaced and resolved by D-08 — downstream agents must not "simplify" this back to step-level `continue-on-error` without rechecking the gate.

</specifics>

<deferred>
## Deferred Ideas

- **Browser console-hydration check on the schedule** (`OCGO_BROWSER=1`, Playwright): rejected for Phase 1 (D-05); revisit only if console-scrape breakage escapes the `-m live` suite in practice.
- **Separate live-tests workflow with its own cron**: rejected for Phase 1 (D-06/D-08 ponytail pick); revisit if piggyback coupling causes real pain.
- **Decoupling inside `publish-pages.yml`** (per-job conclusion via API): held as D-08 fallback only, not planned work unless job-level `continue-on-error` verification fails.

None — discussion stayed within phase scope (REQ-001/REQ-009); no new capabilities were proposed.

</deferred>

---

*Phase: 1-Baseline — Live Contracts & Repo Relocation*
*Context gathered: 2026-12-17*
