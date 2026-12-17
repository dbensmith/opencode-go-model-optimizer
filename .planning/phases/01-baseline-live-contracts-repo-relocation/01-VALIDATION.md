---
phase: "01"
slug: "baseline-live-contracts-repo-relocation"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-17"
---

# Phase 01 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Detail sourced from `01-RESEARCH.md` ## Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest >=9.0.0, ruff >=0.15.0 (dev group, `pyproject.toml`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `uv run pytest tests/test_aa_failure_issue.py tests/test_baseline_golden.py -q` |
| **Full suite command** | `uv run pytest -q && uv run ruff check && uv run ruff format --check .` |
| **Estimated runtime** | ~60 seconds |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest tests/test_aa_failure_issue.py tests/test_baseline_golden.py -q`
- **After every plan wave:** Run `uv run pytest -q && uv run ruff check && uv run ruff format --check .`
- **Before `/gsd-verify-work`:** Full suite must be green, V0 D-08 smoke recorded, REQ-009 verification outputs recorded
- **Max feedback latency:** 120 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 01-W0-V0 | 01 | 0 | REQ-001 (D-01/D-08) | — | Failed live job never replaces last-good deploy | workflow smoke (manual/API, one-off) | `gh workflow run run-optimizer.yml` (scratch dispatch w/ injected failure); jobs API Live Contract Tests conclusion = `failure`; run conclusion = `success`; publish-pages triggers | ❌ W0 — smoke procedure in plan, not a committed test | ⬜ pending |
| 01-01-01 | 01 | 1 | REQ-001 / SC1 | — | N/A | offline unit + source assertions | `uv run pytest -q` exit 0; `uv run ruff check` exit 0; `grep -n 'OCGO_LIVE' .github/workflows/run-optimizer.yml` shows `-m live` | ✅ existing suite | ⬜ pending |
| 01-01-02 | 01 | 1 | REQ-001 / SC2 | — | Exit 4 stays neutral on PR, exit 1 real; publish gates unchanged | existing offline tests + gate inspection | `uv run pytest tests/test_aa_failure_issue.py -q` (4 passed); `scripts/pareto_check.py` exit-4 path untouched | ✅ exists | ⬜ pending |
| 01-01-03 | 01 | 1 | REQ-001 (D-03) | — | Retry absorbs one transient failure without failing job or opening issue | workflow smoke (inject fail-then-pass) | V0-style dispatch: attempt-1 fail, attempt-2 pass ⇒ job `success`, no issue opened | ❌ W0 — smoke only | ⬜ pending |
| 01-01-04 | 01 | 1 | REQ-001 (D-02/D-04/D-07) | — | Issue body carries run link + FAILED nodeids; no credentials in issue | monitor unit tests (fake `gh`) | `uv run pytest tests/test_issue_monitor.py -q` (new/extended) — create/edit body assertions; close-on-recovery | ❌ W0 — new test file | ⬜ pending |
| 01-01-05 | 01 | 1 | REQ-009 / SC3 | — | No hardcoded owner in fixture refresh | one-off verification commands | `git grep -n dbensmith -- README.md docs/ scripts/` zero hits; `gh api repos/ogmodev/ogmo/pages --jq .html_url` = `https://ogmo.dev/ogmo/`; `resolve_snapshot_url()` → `https://ogmodev.github.io/ogmo/snapshot.json` | ✅ commands verified in research | ⬜ pending |
| 01-01-06 | 01 | 1 | SC4 | — | N/A | new offline golden test | `uv run pytest tests/test_baseline_golden.py -q`; runtime deps exactly httpx+pydantic via tomllib probe | ❌ W0 — new test file | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_baseline_golden.py` — SC4 fixture golden (schema_version 1, go tiers heavy=`india-4`, balanced/light=`tango-free`, free=`sierra-free`) + runtime-deps lock
- [ ] Live-mode monitor tests (`tests/test_issue_monitor.py` new, or extended `tests/test_aa_failure_issue.py` without altering the 4 existing tests) — D-02/D-07
- [ ] V0 D-08 smoke procedure in plan verification steps (job conclusion, workflow conclusion, publish trigger, artifact presence, retry behaviour) — D-01/D-03/D-04/D-08

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Job-level continue-on-error renders red check while workflow concludes success and publish-pages still deploys | REQ-001 (D-08) | GitHub Actions semantics for job-level CoE rendering are undocumented; docs verify workflow-success half only | Scratch-branch dispatch of run-optimizer.yml with injected live failure; assert via `gh api .../actions/runs/<id>/jobs` (Live Contract Tests conclusion `failure`) and `gh run view <id> --json conclusion` (`success`); confirm publish-pages run triggers. If check renders green, execute Pattern 6 fallback from RESEARCH.md |
| Retry fail-then-pass yields job success, no issue | REQ-001 (D-03) | Requires live GitHub runner behaviour | Same scratch dispatch with flaky injection: attempt-1 fail, attempt-2 pass ⇒ job `success` |
| Pages serves from ogmodev/ogmo origin | REQ-009 | External service state | `gh api repos/ogmodev/ogmo/pages --jq .html_url`; curl `https://ogmo.dev/ogmo/select.json` |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
