---
phase: 01-baseline-live-contracts-repo-relocation
review: 01-REVIEW.md
fix_report: 01-REVIEW-FIX.md
recorded: 2026-12-17
counts:
  open: 0
  fixed: 9
  skipped: 0
  deferred: 2
---

# Phase 1 — Code Review Disposition

Per-finding outcome ledger for `01-REVIEW.md` (0 critical, 9 warning, 2 info).
Warnings were fixed by `gsd-code-fixer` in the same autonomous run (Warning-only
scope); evidence in `01-REVIEW-FIX.md`. Info findings deferred with reasons below.

| ID | Title | Severity | Disposition | Source |
|----|-------|----------|-------------|--------|
| WR-01 | Started-failing timestamp empty on creation, stays empty forever | warning | fixed | fix 94a8233 (+ format 03636bc); `_started_failing` falls through to now; create paths stamp real timestamp; regression test added |
| WR-02 | Retry appends to log — stale attempt-1 failures leak into summary/outputs/issue | warning | fixed | fix 4a21eb8; retry truncates per-attempt log, combined artifact assembled after; consumers grep final attempt |
| WR-03 | Empty LIVE_STATUS silently no-ops; timeout covers two runs | warning | fixed | fix 128354e; LIVE_JOB_RESULT env: empty+failure/cancelled → failure issue, skipped → no-op; live-tests timeout 10→20 with comment |
| WR-04 | Unknown MONITOR_MODE falls through to AA mode (spurious AA issue) | warning | fixed | fix ad3c7a5; mode normalized, unknown → stderr log + no-op before any gh call; mode tests added |
| WR-05 | gh stderr/results discarded, no timeout; list-failure conflated with no-issue | warning | fixed | fix 7798ba1; timeout=60, rc/stderr logged, _GhListError distinguishes list-failure from no-issue |
| WR-06 | `-rf` + FAILED grep misses ERROR lines (session-fixture/network failures) | warning | fixed | fix 6858d8d; `-rfE` both attempts, grep `^(FAILED\|ERROR) ` in summary + outputs |
| WR-07 | monitor-live lacks job-level continue-on-error (checkout/timeout failure blocks publish gate) | warning | fixed | fix 70f2acd; job-level continue-on-error on monitor-live (and monitor-aa) |
| WR-08 | Golden locks hand-copied flags, asserts only go tiers/top-level keys | warning | fixed | fix a75d1fb; golden parses workflow select invocation/privacy_args, asserts all plans' tiers + key sets |
| WR-09 | Test fake ignores --label; wrong-label regression undetectable | warning | fixed | fix ba6678b; fake honours --label, per-mode label assertions + wrong-label regression test |
| IN-01 | Duplicated live-monitor test | info | deferred | Info severity; Warning-only fix pass skipped it by scope. Harmless duplication; dedupe opportunistically when test_issue_monitor.py next changes. |
| IN-02 | Raw failure text inserted unescaped into public issue markdown | info | deferred | Info severity; Warning-only fix pass skipped it by scope. Cosmetic markdown-breakage risk in issue body only; escape when monitor body rendering next changes. |

Verification after fixes: `uv run pytest -q` → 422 passed, 13 skipped;
`uv run ruff check` clean on touched files; scoped `ruff format --check` clean;
`tests/test_aa_failure_issue.py` unmodified (AA guardrail, D-07).
