---
phase: 01-baseline-live-contracts-repo-relocation
fixed_at: 2026-12-17T18:00:00Z
review_path: .planning/phases/01-baseline-live-contracts-repo-relocation/01-REVIEW.md
iteration: 1
findings_in_scope: 9
fixed: 9
skipped: 0
status: all_fixed
---

# Phase 01: Code Review Fix Report

**Fixed at:** 2026-12-17T18:00:00Z
**Source review:** .planning/phases/01-baseline-live-contracts-repo-relocation/01-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 9 (Warning-severity WR-01..WR-09 only, per fix-pass instructions)
- Fixed: 9
- Skipped: 0 in-scope findings skipped. Info findings IN-01/IN-02 were not attempted in this pass (see Skipped Issues).

**Verification:** All gates ran in the main checkout at the pinned root
(`/home/pengwin/.paseo/worktrees/0uuzkugp/jobless-yak`, sequential mode on the main
working tree per spawning instructions; the root pin guard passed before the first
edit and before every commit). Evidence:

- `uv run pytest -q` → `422 passed, 13 skipped` (exit 0). Includes the unmodified
  `tests/test_aa_failure_issue.py` guardrail (4 tests).
- `uv run ruff check scripts/aa_failure_issue.py tests/test_issue_monitor.py tests/test_baseline_golden.py` → `All checks passed!`
- `uv run ruff format --check` scoped to the same three Python files → `3 files already formatted`
  (repo-wide format has pre-existing planning-doc failures, out of scope).

## Fixed Issues

### WR-01: "**Started failing**" timestamp is empty on creation and stays empty forever

**Files modified:** `scripts/aa_failure_issue.py`, `tests/test_issue_monitor.py`
**Commit:** 94a8233 (+ style-only follow-up 03636bc, ruff-format line wrap)
**Applied fix:** `_started_failing` now falls through to `datetime.now(UTC)` when the
marker value is empty; both create paths pass `_started_failing("")` instead of `""`.
Added `test_live_failure_create_stamps_started_and_update_preserves_it` asserting a
non-empty ISO timestamp on create and its preservation on update.

### WR-02: Retry appends to the log, so the reported FAILED list includes first-attempt failures

**Files modified:** `.github/workflows/run-optimizer.yml`
**Commit:** 4a21eb8
**Applied fix:** Retry writes via `tee` (truncate) to `out/live-tests-retry.txt`;
`attempt_log` tracks the final attempt, the retry output is appended to the combined
`out/live-tests.txt` artifact afterwards, and both the step summary and the
`live_failures` output grep `"$attempt_log"` only.

### WR-03: Empty LIVE_STATUS (job failed before writing outputs) is a silent no-op in the monitor

**Files modified:** `scripts/aa_failure_issue.py`, `.github/workflows/run-optimizer.yml`, `tests/test_issue_monitor.py`
**Commit:** 128354e
**Applied fix:** Workflow passes `LIVE_JOB_RESULT: ${{ needs.live-tests.result }}` and
raises the `live-tests` timeout 10→20 minutes (comment: two attempts share the budget).
`_main_live` maps empty `LIVE_STATUS` + job result `failure`/`cancelled` to `failure`
with a "(live-tests job failed before reporting; see the run log)" failure note;
explicit `skipped` remains a no-op. Added failed-job and skipped-job tests.

### WR-04: Unknown MONITOR_MODE silently falls through to AA mode and can open a spurious AA issue

**Files modified:** `scripts/aa_failure_issue.py`, `tests/test_issue_monitor.py`
**Commit:** ad3c7a5
**Applied fix:** Mode is `(MONITOR_MODE or "aa").strip().lower()`; unknown values print
`unknown MONITOR_MODE ...; no-op` to stderr and return 0 before any `gh` call.
`LIVE_STATUS` comparisons use the same strip/lower normalization. Added tests for
explicit `aa`, `LIVE`, `" live "`, `"Failure"`, and unknown `liv`.

### WR-05: All gh failures are silent, and a failed issue-list is treated as "no issue" (duplicate-create risk)

**Files modified:** `scripts/aa_failure_issue.py`, `tests/test_issue_monitor.py`
**Commit:** 7798ba1
**Applied fix:** `_gh` runs with `timeout=60`, catches `OSError`/`TimeoutExpired`
(logged, rc=127 sentinel result), and logs non-zero exits with stderr.
`_open_issue` raises `_GhListError` on non-zero exit or unparseable/non-list JSON —
distinct from "no issue" — and both `main`/`_main_live` catch it, log, and abort
without creating a duplicate. Test fake `_Result` gained a `stderr` attribute; added
rc!=0 and malformed-JSON no-create tests. The guardrail fake in
`tests/test_aa_failure_issue.py` (read-only, unmodified) still passes because
`_open_issue` never touches `stderr` directly.

### WR-06: Trimmed failure extraction misses ERROR lines (session-fixture failures report nothing)

**Files modified:** `.github/workflows/run-optimizer.yml`, `scripts/aa_failure_issue.py`
**Commit:** 6858d8d
**Applied fix:** Live step runs `pytest ... -rfE` on both attempts and extracts with
`grep -E '^(FAILED|ERROR) '` in both the summary and output blocks; the empty-list
fallback now reads "(no FAILED/ERROR lines recorded; see the run log)". No fenced-block
change (that is IN-02, out of scope).

### WR-07: monitor-live has no job-level continue-on-error, so a monitor checkout/timeout failure fails the workflow and blocks publishing

**Files modified:** `.github/workflows/run-optimizer.yml`
**Commit:** 70f2acd
**Applied fix:** Added job-level `continue-on-error: true` to `monitor-live` (mirroring
`live-tests`) and to `monitor-aa` for consistency, per the finding text. `publish-pages.yml`
untouched; a monitor failure can no longer fail the workflow conclusion or block publishing (D-08).

### WR-08: Baseline golden locks a hand-copied flag set and only primary-plan tier values

**Files modified:** `tests/test_baseline_golden.py`
**Commit:** a75d1fb
**Applied fix:** `_workflow_publish_flags()` parses `run-optimizer.yml` (the
`privacy_args=(...)` definition and the publish `select "${snapshot_args[@]}" ... >
out/site/select.json` invocation) and `_publish_select` runs select with the derived
flags, asserting they equal the locked `PUBLISH_FLAGS`. Tier values are now asserted
for every plan (`go`, `go-plus`, `go-teams`) against explicit `EXPECTED_TIERS`, plus
per-plan payload key sets and nested `profiles`/`settings` key sets.

### WR-09: Issue-monitor test fake ignores the --label argument, so a wrong-label regression is undetectable

**Files modified:** `tests/test_issue_monitor.py`
**Commit:** ba6678b
**Applied fix:** The fake `_gh` parses `--label` and returns the canned issue only when
the queried label matches the label under test (`label=_MOD.LIVE_LABEL` /
`label=_MOD.LABEL` at each call site); `_list_labels` asserts the queried label in
live create/update/recovery and AA explicit/default tests. Added
`test_live_list_ignores_issue_under_other_label` proving cross-label invisibility.
The rc!=0 / malformed-JSON no-create cases required by this finding landed with WR-05
(`test_live_list_failure_aborts_without_creating`) and pass under the label-aware fake.

## Skipped Issues

Info findings were excluded from this Warning-only pass by instruction; recorded here as
skipped-by-scope (not attempted, no edits made for them), so they remain open in REVIEW.md.

### IN-01: test_live_single_failure_lists_exactly_that_line duplicates test_live_failure_opens_an_issue

**File:** `tests/test_issue_monitor.py:107-117`
**Reason:** Skipped — out of scope for this Warning-only fix pass (follow-up tidy; the
duplicate test was left intact, only its fake label wiring was updated under WR-09).
**Original issue:** The test repeats the setup/assertions of
`test_live_failure_opens_an_issue`, adding only a `count(...) == 1` check.

### IN-02: Failure lines are inserted raw into the public issue markdown

**File:** `scripts/aa_failure_issue.py:94-102`
**Reason:** Skipped — out of scope for this Warning-only fix pass (follow-up hardening;
only the WR-06 fallback wording changed, no fencing/truncation applied).
**Original issue:** `failures` is interpolated unescaped into the issue body, outside
any code fence, with no length cap.

---

_Fixed: 2026-12-17T18:00:00Z_
_Fixer: the agent (gsd-code-fixer)_
_Iteration: 1_
