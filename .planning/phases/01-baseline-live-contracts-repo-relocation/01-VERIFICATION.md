---
phase: 01-baseline-live-contracts-repo-relocation
verified: 2026-12-17T17:35:41Z
status: human_needed
score: 14/16 must-haves verified
covered_files: [".github/workflows/run-optimizer.yml", ".planning/phases/01-baseline-live-contracts-repo-relocation/01-01-PLAN.md", ".planning/phases/01-baseline-live-contracts-repo-relocation/01-01-SUMMARY.md", ".planning/phases/01-baseline-live-contracts-repo-relocation/01-02-PLAN.md", ".planning/phases/01-baseline-live-contracts-repo-relocation/01-02-SUMMARY.md", ".planning/phases/01-baseline-live-contracts-repo-relocation/01-03-PLAN.md", ".planning/phases/01-baseline-live-contracts-repo-relocation/01-03-SUMMARY.md", "scripts/aa_failure_issue.py", "tests/test_baseline_golden.py", "tests/test_issue_monitor.py"]
covered_digest: "v4:sha256:0acf0586609a79384795218642a450f65576fbb987e2e726af658fc4666cfcde"
behavior_unverified: 2
overrides_applied: 0
behavior_unverified_items:
  - truth: "A persistent live-contract failure still deploys that cycle's optimize output via publish-pages.yml (workflow_run.conclusion == 'success' gate + docs-site artifact check) even when the Live Contract Tests job is red (D-08 publish leg)"
    test: "On the first scheduled main run post-merge whose Live Contract Tests job is red, list Publish Pages workflow_run runs for that Run Optimizer run and confirm a Pages deploy of that cycle's docs-site artifact"
    expected: "A Publish Pages run triggered by that completed Run Optimizer run deploys the docs-site artifact uploaded that cycle, despite the red live job"
    why_human: "publish-pages.yml workflow_run filters branches:[main], so no branch dispatch can exercise the trigger; the conclusion semantics were proved live (run 50111671256) and both gates are present in code, but the trigger-to-deploy leg itself has never executed with a red live job and cannot be exercised from this branch"
  - truth: "A persistent live failure opens or updates exactly one live-contract-failure issue carrying the failing nodeids and the run URL, and closes it with a comment on recovery — exercised live on main (D-02)"
    test: "On the first persistent live failure on main post-merge, confirm exactly one open live-contract-failure issue exists carrying the FAILED/ERROR lines and run URL; on the next passing scheduled run confirm it is closed with a recovery comment"
    expected: "One open issue after the failing run (edited in place with preserved Started-failing timestamp on repeats), zero open issues and a recovery comment after the passing run"
    why_human: "monitor-live is guarded to refs/heads/main, so every smoke dispatch recorded it skipped and zero issues (01-02 dispatches A/B/C were 0/0/0, not the planned 1/1/0); the script lifecycle is proven offline by fake-gh tests, but the live GitHub side effect on main has never executed and grep cannot prove it"
human_verification:
  - test: "First scheduled main run post-merge with a red Live Contract Tests job: check Publish Pages triggered for that run id and deployed its docs-site artifact"
    expected: "Publish Pages workflow_run run exists for the Run Optimizer run and deploys despite the red live job (D-08 publish leg)"
    why_human: "publish-pages.yml branches:[main] filter makes the leg unexercisable from any branch; recorded NOT-APPLICABLE from branch by explicit human decision 2026-12-17, with workflow-conclusion semantics empirically proved instead (run 50111671256: job failure, workflow success, docs-site present)"
  - test: "First persistent live failure on main post-merge: confirm exactly one open live-contract-failure issue with FAILED lines + run URL; next passing run: confirm recovery comment + close"
    expected: "Single issue open/update/close lifecycle observed live on main (D-02)"
    why_human: "monitor-live requires refs/heads/main; all branch dispatches skipped it by design. Offline fake-gh suite proves the script transitions; the live main leg remains unexercised"
---

# Phase 1: Baseline — Live Contracts & Repo Relocation Verification Report

**Phase Goal:** The scheduled optimizer proves live contracts against the new `ogmodev/ogmo` home, transient AA failures stay neutral, and a failed run never replaces the last-good published JSON.
**Verified:** 2026-12-17T17:35:41Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

Roadmap Success Criteria (ROADMAP.md Phase 1, SC1–SC4) merged with PLAN must_haves truths, deduplicated. Evidence below was re-derived from the codebase and GitHub API by this verifier — SUMMARY claims were treated as hypotheses, not evidence.

| # | Truth | Status | Evidence |
| --- | ----- | ------ | -------- |
| 1 | Persistent live failure renders the Live Contract Tests job red while the Run Optimizer workflow conclusion stays success (D-08 legs a/b) | ✓ VERIFIED | `run-optimizer.yml:70` job-level `continue-on-error: true` on live-tests + terminal fail step (line 142). Independently re-checked via `gh`: run `50111671256` — Live Contract Tests `failure`, workflow `success`, docs-site 91091 bytes, live-tests-log 224 bytes. Re-proved on 01-02 dispatches `50113098864`/`50113317860` (same pattern). |
| 2 | Publish leg: red live job still deploys that cycle's optimize output via the conclusion+artifact gates (D-08) | ⚠️ PRESENT_BEHAVIOR_UNVERIFIED | Gates present: `publish-pages.yml:42-44` (`workflow_run.conclusion == 'success'`, byte-untouched, diff vs pre-phase = 0) and docs-site `has_artifact` check (lines 76–84); docs-site proven uploaded in red-live runs. But `gh run list --workflow publish-pages.yml --event workflow_run --commit 01358c3…` → `[]`: trigger leg recorded NOT-APPLICABLE from branch (branches:[main]) by explicit human decision 2026-12-17. Conclusion semantics empirically proved; trigger→deploy with a red live job never executed. See Human Verification. |
| 3 | Scheduled/dispatch job runs exactly `OCGO_LIVE=1 uv run pytest tests/live -m live` (core command; `-rfE` report flags appended per plan/WR-06), schedule `0 */2 * * *` or workflow_dispatch only, no Playwright/browser step | ✓ VERIFIED | `run-optimizer.yml:68` job `if` (schedule/dispatch only), `:93` `OCGO_LIVE: "1"`, `:103/:108` `uv run pytest tests/live -m live -rfE`; grep for playwright/browser in the workflow: none. |
| 4 | First-attempt-only live failure is retried once in-job and does not fail the job or open an issue; only a second failure does (D-03) | ✓ VERIFIED | Retry block lines 105–111 with `PIPESTATUS[0]` capture (line 104/109); retry writes a truncated per-attempt log (WR-02). Behaviorally exercised: run `50111981345` (fail-then-pass) — Live Contract Tests `success` (re-checked via gh jobs API). |
| 5 | Step summary shows only the trimmed FAILED/ERROR list under `## Live contract tests`; full `out/live-tests.txt` uploads as the `live-tests-log` artifact (D-04) | ✓ VERIFIED | Lines 117–124 (heading + `grep -E '^(FAILED\|ERROR) '` on the final-attempt log) and upload step lines 133–139 (`always()` + hashFiles guard, retention 7, before terminal fail step). Artifact presence/content confirmed on runs 50111671256/50111981345/50113617171 via artifacts API. |
| 6 | Persistent failure opens/updates exactly one `live-contract-failure` issue with failing nodeids + run URL, closes with a comment on recovery (D-02) — live on main | ⚠️ PRESENT_BEHAVIOR_UNVERIFIED | Script lifecycle proven offline: `tests/test_issue_monitor.py` (15 tests: create, create-stamps-started/update-preserves, update-in-place, recovery comment→close, healthy no-op, single-failure, empty-failures, skipped no-op, list-failure abort, wrong-label invisibility) all pass; monitor-live wiring present (`run-optimizer.yml:465-492`). But the live main leg never executed: monitor-live `skipped` on every dispatch (ref guard), zero issues created (verified: `gh issue list --label live-contract-failure` → 0). 01-02 Task 2 planned 1/1/0 live counts; actual 0/0/0 recorded as orchestrator-directed deviation. See Human Verification. |
| 7 | Generalized monitor serves both modes via `MONITOR_MODE` (default `aa`) and the four existing AA tests pass with unchanged behaviour (D-07) | ✓ VERIFIED | `scripts/aa_failure_issue.py:196-247` (mode resolution, unknown-mode no-op WR-04); `git diff 2188ac1..HEAD -- tests/test_aa_failure_issue.py` = 0 lines; AA guardrail tests pass in the full suite (422 passed). monitor-aa invocation unchanged (no MONITOR_MODE env, lines 436–463; WR-07 added job-level CoE only). |
| 8 | `optimize` keeps `needs: test` only — live-tests never added (D-01) | ✓ VERIFIED | `run-optimizer.yml:147-148` `optimize: needs: test`. |
| 9 | Empty/single/skipped edges defined: one FAILED line still opens the issue; success+zero FAILED closes/no-ops; skipped/empty is a no-op (extended by WR-03: empty status + failed job → failure issue) | ✓ VERIFIED | `_main_live` (script lines 131–162) + tests `test_live_single_failure_lists_exactly_that_line`, `test_live_failure_with_empty_failures_still_opens`, `test_live_skipped_status_is_a_noop`, `test_live_empty_status_with_failed_job_opens_issue`, `test_live_empty_status_with_skipped_job_is_a_noop` — all pass. |
| 10 | Transient AA outage exits `4` and is handled neutrally (dedicated neutral PR check); real failure exits `1` (SC2 / REQ-001) | ✓ VERIFIED | `scripts/pareto_check.py:23` verdict map (`4 → neutral`, else failure); `git diff 2188ac1..HEAD` for the file = 0 lines; `test_pareto_check_conclusions_and_non_fatal_api_failure` asserts 0→success/4→neutral/1→failure and passes; PR wiring at `pr-ci.yml:229` unchanged. |
| 11 | A failed run never replaces the last-good published JSON (SC2) | ✓ VERIFIED | Two present gates: docs-site upload only `if: … optimizer_status == '0'` (`run-optimizer.yml:421`) with terminal fail step (lines 428–434), and publish deploy only when `has_artifact` + conclusion success (`publish-pages.yml:42-44, 104`). The red-live deploy sub-leg is truth #2 (behavior-unverified); the failed-optimize-never-deploys direction is enforced by these static gates. |
| 12 | Push events never open or close the live issue (D-06) | ✓ VERIFIED | live-tests `if` excludes push (line 68); monitor-live `if` requires schedule/dispatch on main (lines 467–470); script no-ops on skipped status (test passes). |
| 13 | SC4 baseline golden: `schema_version == 1`, plans `[go, go-plus, go-teams]`, exact go tiers heavy=india-4, balanced=light=tango-free, free=sierra-free (SC4) | ✓ VERIFIED | `tests/test_baseline_golden.py:102-112` asserts schema_version, plan order, and tiers for **every** plan (WR-08 strengthened the original go-only lock); fixture consumed via `snap_path`, no network. Test passes (3 passed, re-run by verifier). |
| 14 | Top-level key set equals exactly the 14-key lock; runtime deps exactly {httpx, pydantic} | ✓ VERIFIED | Key-set lock test (lines 115–132) and tomllib deps lock (lines 135–143); `pyproject.toml:17-20` carries only `httpx>=0.28.1,<1`, `pydantic>=2.12.0,<3`. Both pass. |
| 15 | REQ-009 relocation verified-and-closed: zero `dbensmith` hits over README/docs/scripts; canonical `ogmo.dev/ogmo` URLs; github.io only as fork/dynamic template; Pages from new origin; origin-derived refresh with no hardcoded owner; package/CLI/module unchanged; origin-less edge fails loudly | ✓ VERIFIED | All re-run by verifier: `git grep dbensmith -- README.md docs/ scripts/` → 0; canonical counts README 15 / consumer doc 3; github.io occurrences are only `<owner>.github.io` templates + dynamic derivation (`refresh_test_fixtures.py:32`); `gh api repos/ogmodev/ogmo/pages` → `https://ogmo.dev/ogmo/`; `resolve_snapshot_url()` → `https://ogmodev.github.io/ogmo/snapshot.json`; origin-less probe → `None None` + cannot-resolve SystemExit (exit 1, no fallback URL); `pyproject.toml:2,23` name/CLI unchanged; published select.json parses schema_version 1. |
| 16 | (backstop) Tier and key-set equality in the golden is exact string/code-point equality, no normalization | ✓ VERIFIED | Explicit evidence: golden uses plain `==` against literal string sets (lines 106–132); grep for `lower()/upper()/casefold/normalize` in the test file → none; the passing test exercises the equality directly. Not abstained — evidence exists in test source. |

**Score:** 14/16 truths verified (2 present, behavior-unverified)

### Required Artifacts

| Artifact | Expected | Status | Details |
| -------- | -------- | ------ | ------- |
| `.github/workflows/run-optimizer.yml` | Hardened live-tests job + monitor-live job | ✓ VERIFIED | Exists, substantive (492 lines), wired (monitor jobs invoke the script; jobs API confirms execution). `verify.artifacts` 3/3 for 01-01. |
| `scripts/aa_failure_issue.py` | Parameterized monitor (aa default / live) | ✓ VERIFIED | Exists (251 lines), wired by both monitor jobs; offline lifecycle tests pass. |
| `tests/test_issue_monitor.py` | Offline live-mode fake-gh suite | ✓ VERIFIED | Exists (284 lines, 15 tests), all pass. |
| `.github/workflows/publish-pages.yml` | Conditional Pattern 6 fallback only; otherwise untouched | ✓ VERIFIED | Untouched on the primary path (diff vs pre-phase = 0 lines) per V0 verdict; conclusion + artifact gates intact. |
| `tests/test_baseline_golden.py` | Offline golden (tiers/key-set/deps locks) | ✓ VERIFIED | Exists (143 lines), derives publish flags from the workflow and locks them (WR-08); 3 tests pass. |

### Key Link Verification

`verify.key-links` reported 5/7 (exit 1) with two "Target not referenced in source" results. Both are tool false negatives, manually verified below — the links are cross-workflow GitHub-semantics links, not literal file references, and the literal-reference heuristic cannot see them. They are **not** counted as unwired:

| From | To | Via | Status | Details |
| ---- | ---- | --- | ------ | ------- |
| run-optimizer.yml | publish-pages.yml | Job-level CoE keeps workflow conclusion success → publish gate deploys | ✓ WIRED (manual) | live-tests CoE (line 70) + publish gate (publish-pages.yml:44); empirically proved by run 50111671256 (job failure, workflow success, docs-site uploaded). Tool flagged "target not referenced" — expected, workflows never name each other. Deploy trigger leg = truth #2 (behavior-unverified). |
| run-optimizer.yml | publish-pages.yml | Deploy rests on docs-site artifact (uploads only on optimizer_status==0) | ✓ WIRED (manual) | Upload gate line 421; publish `has_artifact` gate lines 76–84/104. Same tool false negative. |
| run-optimizer.yml | scripts/aa_failure_issue.py | monitor-live env MONITOR_MODE=live, LIVE_STATUS/LIVE_FAILURES/RUN_URL/GH_TOKEN | ✓ WIRED | Lines 484–492; tool verified. |
| run-optimizer.yml | scripts/aa_failure_issue.py | monitor-aa invocation unchanged (default mode) | ✓ WIRED | Lines 455–463, no MONITOR_MODE; tool verified. |
| tests/test_baseline_golden.py | tests/fixtures/live_snapshot.json | snap_path fixture; never fetches live | ✓ WIRED | Tool verified; test source has no network fetch. |
| scripts/refresh_test_fixtures.py | tests/fixtures/live_snapshot.json | resolve_snapshot_url origin derivation is the only refresh source | ✓ WIRED | Tool verified; resolver re-run by verifier. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
| -------- | ------------- | ------ | ------------------ | ------ |
| live-tests step → job outputs | live_status / live_failures | Final-attempt pytest log (`grep -E '^(FAILED\|ERROR) ' "$attempt_log"`) via GITHUB_OUTPUT heredoc | Yes — real pytest output; artifacts downloaded from dispatch runs contained the injected FAILED lines | ✓ FLOWING |
| monitor-live → issue body | LIVE_FAILURES / RUN_URL | needs.live-tests.outputs → env → `_live_issue_body` → `--body-file -` stdin | Yes (offline-proven; live main leg = truth #6 behavior-unverified) | ✓ FLOWING (offline) |
| Golden test → fixture | snap_path | tests/conftest.py fixture round-trip of frozen live_snapshot.json | Yes — frozen fixture, no live fetch | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| Red job + green workflow + artifacts (D-08 a/b) | `gh run view 50111671256` + jobs/artifacts APIs | Live job `failure`, workflow `success`, docs-site + live-tests-log present | ✓ PASS |
| Fail-then-pass retry absorbed (D-03) | `gh run view 50111981345` + jobs API | Live job `success`, workflow `success` | ✓ PASS |
| Monitor lifecycle + AA guardrail + golden | `uv run pytest tests/test_baseline_golden.py tests/test_issue_monitor.py tests/test_aa_failure_issue.py -q` | 23 passed | ✓ PASS |
| Full suite, zero regressions (SC1) | `uv run pytest -q` | 422 passed, 13 skipped (skips are pre-existing live/browser env gates) | ✓ PASS |
| Lint (SC1) | `uv run ruff check` | All checks passed | ✓ PASS |
| Relocation (SC3) | slug grep, Pages API, resolver, origin-less probe (see truth #15) | 0 hits; ogmo.dev Pages; origin-derived URL; loud failure with no fallback | ✓ PASS |
| Publish trigger leg (D-08) | `gh run list --workflow publish-pages.yml --event workflow_run --commit <head>` | `[]` — branch-filtered, recorded N/A | ? SKIP → human verification |

### Probe Execution

No `scripts/*/tests/probe-*.sh` probes declared or implied by the plans — Step 7c not applicable.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ----------- | ----------- | ------ | -------- |
| REQ-001 | 01-01, 01-02, 01-03 | Scheduled live run executes the exact command; failures surface in summary; transient AA exit 4 neutral; failed run never replaces last-good; ruff+pytest green, zero regressions | ✓ SATISFIED (with 2 post-merge live legs behavior-unverified, truths #2/#6) | Truths #1–#14; full suite 422 passed; ruff check clean. No orphaned REQ-001 items — all plan requirement IDs accounted for. |
| REQ-009 | 01-03 | Verify-and-close ogmodev/ogmo relocation; canonical URLs; zero dbensmith; Pages from new origin; origin-derived refresh; package identity unchanged | ✓ SATISFIED | Truth #15 — every check independently re-run by verifier. |

Traceability cross-check: REQUIREMENTS.md maps REQ-001 + REQ-009 to Phase 1; both appear in PLAN frontmatter (01-01: REQ-001; 01-02: REQ-001; 01-03: REQ-001+REQ-009). No orphaned requirements. No requirement ID left unaccounted.

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|-----------|-----------|--------|---------|----------|-----------------|---------|
| tests/test_issue_monitor.py | REQ-001 | 15 | 0 | No — fake-gh records calls; assertions on call sequences/bodies | Behavioral (multi-step lifecycle) | ✓ |
| tests/test_aa_failure_issue.py | REQ-001 (D-07 guardrail) | 4 | 0 | No | Behavioral | ✓ (file untouched, diff 0) |
| tests/test_baseline_golden.py | REQ-001 (SC4) | 3 | 0 | No — expected tiers/key-sets are hand-locked literals, not computed from the SUT; flags derived from workflow but asserted equal to the locked set | Value (exact equality) | ✓ |

**Disabled tests on requirements:** 0 in linked files (the 13 suite skips are env-gated live/browser tests, pre-existing design).
**Circular patterns detected:** 0.
**Insufficient assertions:** 0.

### Decision Coverage

All trackable CONTEXT.md decisions are honored by shipped artifacts (8/8, non-blocking gate via `check.decision-coverage-verify`).

### Prohibitions (judgment-tier — LLM-judge verdicts, human review recommended)

These carry no `verification:` tier in the PLANs, so they are judged here explicitly rather than silently absorbed. Verdicts are non-authoritative; two depend on the behavior-unverified main legs:

| # | Prohibition | Judge verdict | Basis |
| - | ----------- | ------------- | ----- |
| P1 (01-01) | MUST NOT swallow a persistent live failure as green-only warning with no tracked issue | Satisfied in code; live leg unverified (truth #6) | Red job proved live; monitor+issue lifecycle wired and offline-proven |
| P2 (01-01) | MUST NOT couple publishing to the live check | Satisfied | `optimize.needs` = test only; publish artifact gate intact |
| P3 (01-01) | MUST NOT create one issue per failed run | Satisfied | List-by-label limit 1, edit-or-create (script lines 62–84, 179–192); tests pass |
| P4 (01-02) | MUST NOT let a red live check replace/block/corrupt the last-good deploy | Satisfied in code; deploy leg unverified (truth #2) | Conclusion + artifact gates present; docs-site uploaded in red runs |
| P5 (01-02) | MUST NOT report transient exit 4 as failure or exit 1 as neutral | Satisfied | pareto_check.py:23 + dedicated test; file untouched |
| P6 (01-03) | MUST NOT hardcode an owner/repo/domain into fixture-refresh derivation | Satisfied | Dynamic f-string derivation only (line 32); diff 0; origin-less probe fails loudly |
| P7 (01-03) | MUST NOT silently re-baseline the golden in CI | Satisfied | Golden has no fetch/refresh path; no workflow runs the refresh script |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| .planning/phases/01-…/01-PATTERNS.md, 01-RESEARCH.md, 01-REVIEW.md | — | `uv run ruff format --check .` exits 1: 3 planning-markdown files would be reformatted (embedded code blocks) | ⚠️ Warning | Shipped Python/YAML is clean and SC1 gates (ruff check + pytest) pass, but branch CI's format step (ci.yml:31/111) would fail on these docs. Pre-existing, tracked in deferred-items.md as a pre-merge fix; no must-have falsified. |
| scripts/aa_failure_issue.py | 122 | IN-02 (info, deferred by disposition): trimmed failure text inserted raw into the public issue body, no fence/truncation | ℹ️ Info | Cosmetic markdown-breakage risk in the issue body only; IN-01 (duplicate test) likewise deferred. Both recorded in 01-REVIEW-DISPOSITION.md; neither blocks the goal. |

No debt markers (TBD/FIXME/XXX/TODO/HACK) in any phase-modified source file. No stubs: no empty handlers, no static returns — the monitor branches on real env signals and the golden asserts exact values.

### Human Verification Required

### 1. Publish-trigger leg on main (D-08)

**Test:** On the first scheduled main run post-merge with a red Live Contract Tests job, confirm a Publish Pages workflow_run run exists for that Run Optimizer run and deploys its docs-site artifact.
**Expected:** Publish deploys that cycle's output despite the red live job.
**Why human:** `publish-pages.yml` filters `branches: [main]` — unexercisable from any branch. Human decision 2026-12-17 recorded it NOT-APPLICABLE from branch; this verifier proved the load-bearing semantics live instead (run 50111671256: job `failure` + workflow `success` + docs-site uploaded) and re-confirmed both gates in code. That is strong evidence, but it is not the trigger firing — hence behavior-unverified, not passed and not failed.

### 2. Monitor-live issue lifecycle on main (D-02)

**Test:** On the first persistent live failure on main, confirm exactly one open `live-contract-failure` issue with the FAILED lines + run URL; on the next passing run, confirm the recovery comment and close.
**Expected:** Single-issue open/update/close observed live.
**Why human:** monitor-live requires `refs/heads/main`; all six smoke dispatches recorded it `skipped` with zero issues. The script transitions are proven by 15 offline fake-gh tests; the live GitHub side effect has never run.

---

_Verified: 2026-12-17T17:35:41Z_
_Verifier: the agent (gsd-verifier)_
