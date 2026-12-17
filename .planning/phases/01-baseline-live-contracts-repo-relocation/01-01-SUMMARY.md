---
phase: 01-baseline-live-contracts-repo-relocation
plan: "01"
subsystem: testing
tags: [github-actions, live-contract-tests, issue-monitor, continue-on-error]

requires: []
provides:
  - "Hardened live-tests job: job-level continue-on-error, one in-job retry with PIPESTATUS capture, trimmed FAILED summary, live-tests-log artifact, live_status/live_failures job outputs"
  - "Generalized issue monitor in scripts/aa_failure_issue.py serving aa-failure (default) and live-contract-failure via MONITOR_MODE, plus monitor-live job"
  - "Empirical V0 D-08 evidence: red Live Contract Tests job with green workflow conclusion on clean dispatch"
affects: ["01-02 (primary path confirmed — Pattern 6 fallback NOT required)", "live-contract-failure issue lifecycle on main post-merge"]

actuals:
  tokens: 3745
  tasks: 3
  commits: 2
plan_head_before: 2188ac1246a042609d7c30654817ec34d5152872
plan_head_after: 8620f0d24fc583830ffbf3e636e76d8c1df8c5e3

tech-stack:
  added: []
  patterns: ["job-level continue-on-error + explicit live_status job output (monitor keys off output, not needs-result)", "ci.yml collect-then-fail shape with PIPESTATUS[0] capture", "trimmed ^FAILED summary extraction + always() log artifact before terminal fail step"]

key-files:
  created: [tests/test_issue_monitor.py]
  modified: [.github/workflows/run-optimizer.yml, scripts/aa_failure_issue.py]

key-decisions:
  - "D-08 primary path empirically confirmed: job-level continue-on-error renders Live Contract Tests red (job conclusion failure) while the workflow concludes success and docs-site uploads — Pattern 6 fallback (publish-pages decoupling) NOT required; plan 01-02 takes the primary path"
  - "V0 publish-trigger leg recorded NOT-APPLICABLE from a feature branch (publish-pages.yml workflow_run filters branches:[main]) per explicit human decision 2026-12-17 — not a failure; first red-live scheduled main run post-merge is the live proof"
  - "V0 smoke isolation: first dispatch was confounded by test-job failures, so a second clean persistent dispatch on the scratch branch isolated the CoE variable before verdict"

patterns-established:
  - "Pattern: live failure surfaces as red job + green workflow via job-level CoE; monitor reads live_status/live_failures job outputs only"
  - "Pattern: scratch-branch smoke scaffolding (stub + comment-preserved command string) is pushed, dispatched, then deleted with the branch — never merged"

requirements-completed: [REQ-001]

coverage:
  - id: D1
    description: "Persistent live failure renders red Live Contract Tests job, workflow stays success, docs-site uploads, live-tests-log artifact present; fail-then-pass retry absorbed with job success"
    requirement: "REQ-001"
    verification:
      - kind: manual_procedural
        ref: "gh run 50111671256 (persistent) and 50111981345 (fail-then-pass) on scratch/v0-smoke — jobs API conclusions recorded in V0 section"
        status: pass
    human_judgment: false
  - id: D2
    description: "Generalized monitor lifecycle (live create/update/close/noop/skipped/single/empty) with AA behaviour unchanged and guardrail file untouched"
    requirement: "REQ-001"
    verification:
      - kind: unit
        ref: "tests/test_issue_monitor.py + tests/test_aa_failure_issue.py (12 passed)"
        status: pass
    human_judgment: false

duration: 48min
completed: 2026-12-17
status: complete
---

# Phase 01 Plan 01: Live-Contract Hardening & Generalized Monitor Summary

**Scheduled live tests now fail red without blocking publishing — job-level continue-on-error with one retry, trimmed summary and log artifact, wired to a single parameterized monitor for the aa-failure and live-contract-failure issues, with the D-08 design proven live on GitHub Actions.**

## Performance

- **Duration:** 48 min (including the Task 2→3 human-verify checkpoint wait)
- **Started:** 2026-12-17T16:32:06Z
- **Completed:** 2026-12-17T17:20:00Z
- **Tasks:** 3
- **Files modified:** 3 source files (+ this SUMMARY and deferred-items.md)

## Accomplishments
- Hardened `live-tests` job per D-01/D-03/D-04/D-05/D-06: job-level `continue-on-error: true`, in-job scaffolding retains one retry (`-rf`, `PIPESTATUS[0]`), deduplicated `^FAILED ` summary under `## Live contract tests`, `live-tests-log` artifact (always(), retention 7) before the terminal fail step, and `live_status`/`live_failures` job outputs. `optimize` still `needs: test` only.
- Generalized `scripts/aa_failure_issue.py` per D-07: `MONITOR_MODE` unset/`aa` reproduces AA behaviour byte-for-byte at the gh-call level (4 guardrail tests green, `tests/test_aa_failure_issue.py` untouched); `live` mode drives the single `live-contract-failure` issue (create/update-in-place preserving Started-failing, close-on-recovery, healthy/skipped no-ops, single-failure and empty-failures edges) via new `monitor-live` job.
- Empirically settled D-08 with three real `workflow_dispatch` runs (see V0 section): red job + green workflow + artifact proven on a clean dispatch; retry leg proven; Pattern 6 fallback NOT required.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end live-failure path — hardened live-tests job wired to generalized monitor (tracer)** - `53fb0bd` (feat)
2. **Task 2: Complete live-mode lifecycle coverage** - `8620f0d` (test)
3. **Task 3: V0 D-08 smoke** - no source commit by design: scaffolding lived only on deleted scratch branch `scratch/v0-smoke` (328d184, 01358c3, 85ec28d — pushed for dispatch, deleted local+remote after; final branch history contains none of them). Evidence recorded below.

**Plan metadata:** the `docs(01-01)` commit containing this SUMMARY (see git log).

## Files Created/Modified
- `.github/workflows/run-optimizer.yml` - job-level CoE, retry/PIPESTATUS live step, outputs, live-tests-log upload, terminal fail step, monitor-live job
- `scripts/aa_failure_issue.py` - MONITOR_MODE parameterization (aa default; live label/title/env lifecycle)
- `tests/test_issue_monitor.py` - offline fake-gh live-mode suite (create, update, close, healthy-noop, skipped-noop, single, empty) + AA-default regression

## Decisions Made
- **D-08 primary path confirmed (V0 verdict below):** plan 01-02 executes its primary path; the Pattern 6 fallback (per-job conclusion check in publish-pages.yml) is NOT armed. `publish-pages.yml` untouched in this plan (diff 0 lines).
- **Publish-trigger leg N/A from branch:** accepted explicitly by human decision 2026-12-17; recorded not-applicable, never as failed.

## V0 Smoke Evidence (D-08) — Task 3

Method: scratch branch `scratch/v0-smoke` from `8620f0d`, scaffolding commits pushed only for dispatch, branch deleted afterwards (local + remote). RUN_ID/RETRY_RUN_ID captured from dispatch output URLs (last path segment), HEAD_SHA derived per run via `gh run view --json headSha`. Final branch diff for `run-optimizer.yml` vs `8620f0d` is 0 lines and the live step still runs the exact `uv run pytest tests/live -m live -rf` command (lines 101/105); `publish-pages.yml` diff is 0 lines.

### Dispatch 1 — confounded (recorded for transparency, not used for the verdict)
- RUN_ID `50111405197` (HEAD `328d1847883c8c5b085e490a2fbdec7bb717a9fd`), always-fail stub replacing the pytest command.
- Live Contract Tests job conclusion: **failure**; `live-tests-log` artifact present (224 bytes, two injected FAILED lines — both attempts logged).
- Workflow conclusion: **failure** — but attributable to the `test` job failing (optimize skipped): pre-existing branch ruff-format failures in two planning md files plus `test_docsify_pages.py` asserting the exact pytest command string the stub replaced. Legs (a)/(b) therefore **not isolated** by this dispatch.

### Dispatch 2 — clean persistent failure (the verdict dispatch)
Scaffolding v2: stub kept, exact command string preserved in a comment inside the live block (satisfies the docsify assertion), the two planning md files ruff-formatted (scratch only) so the test gate passes.
- RUN_ID `50111671256` (HEAD `01358c3d910adf7aee2188b826d35d6fdf5572ca`), URL https://github.com/ogmodev/ogmo/actions/runs/50111671256
- **Live Contract Tests job conclusion: `failure`** — D-08(a) PASS: job renders red despite job-level continue-on-error.
- **Workflow conclusion: `success`** — D-08(b) PASS: job-level CoE rescues the workflow conclusion. (`test` job success, `Run Optimizer & Publish Site` success.)
- **live-tests-log artifact: present** (224 bytes; downloaded and verified: two identical injected `FAILED tests/live/test_contract.py::test_smoke_injected` lines). Pitfall P2 check PASS.
- `docs-site` artifact uploaded for the run (91091 bytes) — optimize output available to publish that cycle.
- Publish Pages triggered for HEAD_SHA: **no — NOT-APPLICABLE from a feature branch** (`gh run list --workflow publish-pages.yml --event workflow_run --commit 01358c3…` → `[]`; publish-pages.yml `workflow_run` filters `branches: [main]`). Per human decision this leg is N/A, not failed. (On main the gate is live: publish runs 50081161154 / 50005466877 succeeded via workflow_run.)
- Monitor live contract failures job: `skipped` (its `if` requires `refs/heads/main` — by design on a branch). needs-visible result is not exposed as a field by the jobs API; the job conclusion above is the observed signal, and monitor-live keys off `live_status` output by design (Pitfall P4).
- Issue opened: **none** (`live-contract-failure` issues: `[]` before and after) — expected, monitor job skipped on non-main ref.

### Dispatch 3 — fail-then-pass retry leg
Scaffolding v3: counter stub (locally pre-verified: attempt 1 print FAILED + exit 1, attempt 2 pass + exit 0); live block comment/string and md format fixes retained from v2.
- RETRY_RUN_ID `50111981345` (HEAD `85ec28d2023c155a5d809d052d401a26c9524d57`), URL https://github.com/ogmodev/ogmo/actions/runs/50111981345
- **Live Contract Tests job conclusion: `success`** — D-03 PASS: first-attempt failure absorbed by the one retry; live step outcome success, terminal fail step skipped.
- Workflow conclusion: `success` (`test` success, optimize success, docs-site uploaded 91089 bytes).
- `live-tests-log` artifact present (234 bytes; downloaded: transient FAILED line + `1 passed`).
- Issue opened: **none** (`live-contract-failure` list `[]`, title search `[]`) — D-03 criterion PASS (monitor also skipped by ref guard on this branch).
- Publish Pages for retry HEAD_SHA: `[]` — same NOT-APPLICABLE branch filter as dispatch 2.

### V0 verdict
Both proven legs pass on the clean dispatch: **(a) job red + (b) workflow green + artifact present**, and the retry leg passes. **Pattern 6 fallback NOT required** — plan 01-02 takes the primary path. The publish-trigger and monitor-live issue legs can only exercise on `main` post-merge (branch filters/guards); both remaining proofs are recorded in the phase `deferred-items.md`, explicitly not as failures.

## Deviations from Plan

### Human-authorized deviation
**1. [Partial smoke accepted] Publish-trigger leg marked NOT-APPLICABLE from branch**
- **Found during:** Task 3 checkpoint (human-verify, gate blocking-human)
- **Issue:** Plan Task 3 requires a Publish Pages workflow_run triggered for the dispatched commit, but `publish-pages.yml` filters `workflow_run.branches: [main]` and the dispatchable branch carrying Tasks 1–2 is a feature branch.
- **Fix:** Human decision 2026-12-17 ("verified"): feature-branch dispatch proves red-job, green-workflow, artifact and retry legs; publish leg recorded NOT-APPLICABLE (above), plan 01-02 primary path unless a proven leg fails.
- **Files modified:** none (evidence-only deviation, recorded in this SUMMARY)

**Total deviations:** 1 human-authorized (no auto-fix rules invoked; no Rule 1–3 fixes needed — Tasks 1–2 executed as written, Task 2 required no script fix).
**Impact on plan:** None on shipped code. Residual main-branch proofs tracked in deferred-items.md.

## Issues Encountered
- **Confounded first V0 dispatch (50111405197):** test job failed on (i) pre-existing ruff-format failures in `01-PATTERNS.md`/`01-RESEARCH.md` (committed before plan execution, absent on main) and (ii) `test_docsify_pages.py::test_workflow_has_pages_and_pr_comment` asserting the exact live command string replaced by the v1 stub. Isolated by scratch-only v2 scaffolding (comment-preserved command string + md formatting on the scratch branch only) and re-dispatched clean (50111671256). The md format defect is pre-existing and out of this plan's scope — logged in `deferred-items.md` for the 01-03 plan-level gate / pre-merge fix. Locally on the final branch: `uv run ruff format --check .` still reports those 2 files; `uv run ruff check .` clean; full pytest 411 passed, 13 skipped.
- No stubs found in created/modified files (scan for TODO/FIXME/placeholder/empty-value patterns: clean). No skipped tests introduced; no publish-pages.yml edit (diff 0).

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Plan 01-02 takes the primary path (Pattern 6 fallback NOT required per V0 verdict). Publish and monitor-live legs get their live proof on the first scheduled main runs after merge (branch guards documented above).
- No blockers. Deferred: branch ruff-format defect in the two planning md files (see deferred-items.md) must be fixed before merge / at the 01-03 gate, or branch CI stays red on the format step.
- Verification on final branch: `uv run pytest tests/test_issue_monitor.py tests/test_aa_failure_issue.py -q` → 12 passed; `uv run pytest -q` → 411 passed, 13 skipped; `uv run ruff check .` clean; AA guardrail file and publish-pages.yml diffs 0 lines.

---
*Phase: 01-baseline-live-contracts-repo-relocation*
*Completed: 2026-12-17*

## Self-Check: PASSED

All claimed files exist (SUMMARY, deferred-items.md, test_issue_monitor.py, aa_failure_issue.py, run-optimizer.yml); commits 53fb0bd and 8620f0d are ancestors of HEAD; scratch branch `scratch/v0-smoke` confirmed deleted locally and on origin.
