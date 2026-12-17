---
phase: 01-baseline-live-contracts-repo-relocation
plan: "02"
subsystem: testing
tags: [publish-pages, live-contract-tests, issue-monitor, workflow-dispatch]

requires:
  - phase: 01-baseline-live-contracts-repo-relocation (plan 01-01)
    provides: "V0 D-08 verdict (primary path confirmed) and scratch-branch injection method in 01-01-SUMMARY.md; generalized monitor + hardened live-tests job"
provides:
  - "Task 1 path decision recorded on V0 evidence: PRIMARY path executed — publish-pages.yml byte-untouched (zero diff), workflow_run.conclusion == 'success' gate intact"
  - "Task 2 two-dispatch smoke evidence (A/B/C on scratch/01-02-smoke, deleted after): repeated injected failures render red Live Contract Tests job with green workflow and docs-site present; monitor-live skipped off-main by ref guard with zero issues created; clean dispatch success with zero open issues"
affects: ["first scheduled main runs post-merge (publish-trigger and monitor-live issue legs get live proof there; already tracked in deferred-items.md)"]

actuals:
  tokens: 3599
  tasks: 2
  commits: 0
plan_head_before: da4bd789afba288ec2a9c806cb3284e96b7a4fcb
plan_head_after: da4bd789afba288ec2a9c806cb3284e96b7a4fcb

tech-stack:
  added: []
  patterns: ["primary-path zero-diff publish gate (job-level continue-on-error keeps workflow conclusion success)", "scratch-branch dispatch smoke with stub command-string preservation, deleted local+remote"]

key-files:
  created: []
  modified: []

key-decisions:
  - "PRIMARY path executed (Pattern 6 fallback NOT required): V0 clean dispatch 50111671256 recorded Live Contract Tests job conclusion failure with workflow conclusion success and docs-site uploaded — publish-pages.yml left byte-untouched, gate lines 42-44 still require workflow_run.conclusion == 'success'"
  - "Monitor-live issue legs recorded NOT-APPLICABLE from a feature/scratch branch (job if requires refs/heads/main): A/B/C dispatches show monitor-live skipped and zero issues; lifecycle remains proven offline (12 fake-gh tests) and live proof is deferred to first persistent failure on main post-merge — recorded, not failed (01-01 precedent)"
  - "No wiring or script defect exposed by the smoke, so no fix and no new test landed (tdd_mode is false; offline anchor green before and after)"

patterns-established:
  - "Pattern: dispatch-smoke scaffolding (injected stub + comment-preserved command string + scratch-only md formatting) lives only on a scratch branch that is deleted local+remote; final branch keeps the exact live command"

requirements-completed: [REQ-001]

coverage:
  - id: D1
    description: "Publish decoupling settled on V0 evidence: primary path, publish-pages.yml zero diff, conclusion gate intact, docs-site artifact gate unchanged"
    requirement: "REQ-001"
    verification:
      - kind: manual_procedural
        ref: "01-01-SUMMARY V0 dispatch 50111671256 (job failure, workflow success, docs-site 91091 bytes); re-verified live in this plan's dispatches A/B (50113098864, 50113317860)"
        status: pass
      - kind: unit
        ref: "git diff HEAD -- .github/workflows/publish-pages.yml = 0 lines"
        status: pass
    human_judgment: false
  - id: D2
    description: "Repeated injected live failures keep workflow green with docs-site uploaded; clean dispatch green; zero live-contract-failure issues after each dispatch; push path no-op by job-if + offline skipped test"
    requirement: "REQ-001"
    verification:
      - kind: manual_procedural
        ref: "dispatches A 50113098864, B 50113317860, C 50113617171 on scratch/01-02-smoke (jobs API conclusions + artifacts recorded below)"
        status: pass
      - kind: unit
        ref: "tests/test_issue_monitor.py + tests/test_aa_failure_issue.py (12 passed); full suite 414 passed, 13 skipped"
        status: pass
    human_judgment: false

duration: 7min
completed: 2026-12-17
status: complete
---

# Phase 01 Plan 02: Publish Safety & Two-Dispatch Smoke Summary

**Primary D-08 path proven sufficient with a zero-diff publish gate — two injected-failure dispatches rendered a red Live Contract Tests job under a green workflow with the docs-site artifact present, the clean dispatch stayed green, and no live-contract issue was created off-main (monitor-live ref guard), leaving exit-4/exit-1 PR semantics byte-untouched.**

## Performance

- **Duration:** 7 min
- **Started:** 2026-12-17T17:23:01Z
- **Completed:** 2026-12-17T17:28:00Z
- **Tasks:** 2
- **Files modified:** 0 source files (evidence-only plan; this SUMMARY is the only new file)

## Accomplishments
- Task 1 branch decision taken from plan 01-01's recorded V0 values and executed as the primary path: `.github/workflows/publish-pages.yml` untouched (diff 0 lines), gate at lines 42–44 still `github.event.workflow_run.conclusion == 'success'`, docs-site artifact-exists check (lines 76–84) unchanged, no display-name job matching, no new API-calling steps. `run-optimizer.yml` optimize gate (`optimizer_status == '0'` docs-site upload, now line 417) unchanged.
- Task 2 smoke executed for real with three `workflow_dispatch` runs on scratch branch `scratch/01-02-smoke` (scaffolding pushed for dispatch, branch then deleted local + remote; final branch diff for `run-optimizer.yml` is 0 lines and the exact `uv run pytest tests/live -m live -rf` command is intact at lines 101/105):
  - Dispatch A (injected persistent failure, HEAD `8685951`): Live Contract Tests **failure**, test **success**, Run Optimizer & Publish Site **success**, workflow conclusion **success**, `live-tests-log` (198 bytes) and `docs-site` (91084 bytes) present; Monitor live contract failures **skipped** (ref guard); open `live-contract-failure` issues **0**.
  - Dispatch B (same injected failure, same HEAD): identical conclusions (live **failure**, workflow **success**, `docs-site` 91062 bytes); monitor-live **skipped**; open issues still **0** (no duplicate created).
  - Dispatch C (injected pass stub, HEAD `f69542e`): Live Contract Tests **success**, workflow **success**, `docs-site` 91087 bytes; monitor-live **skipped** (ref guard); open issues **0** — task verify command `gh issue list --label live-contract-failure --state open --json number,title --jq 'length'` outputs `0` after C and did not exceed `1` after B.
- Push no-op evidenced: `live-tests` job if (schedule/workflow_dispatch only, line 68) and `monitor-live` if (schedule/workflow_dispatch on main, lines 462–465) exclude push; offline `test_live_skipped_status_is_a_noop` passes; historical main push run `49445258032` shows Live Contract Tests `skipped` (pre-monitor-live code, pattern consistent).
- Offline gates on final branch: `uv run pytest tests/test_issue_monitor.py tests/test_aa_failure_issue.py -q` → 12 passed; `uv run pytest -q` → 414 passed, 13 skipped; `uv run ruff check` → clean; `git diff HEAD -- scripts/pareto_check.py` → 0 lines (exit-4-neutral/exit-1-failure line 23 untouched).

## Task Commits

Each task was committed atomically — both tasks are evidence-only by design (primary path = zero diff; smoke exposed no defect), so there are no task source commits:

1. **Task 1: Pattern 6 publish decoupling — conditional on V0 outcome** - no source commit: primary path executed, `publish-pages.yml` diff 0 lines (see Task 1 evidence below).
2. **Task 2: Two-dispatch integration smoke** - no source commit: smoke scaffolding lived only on deleted scratch branch `scratch/01-02-smoke` (`8685951`, `f69542e` — pushed for dispatch, deleted local + remote after; final branch history contains none of them). No wiring/script defect was exposed, so no fix or new test landed.

**Plan metadata:** the `docs(01-02)` commit containing this SUMMARY (see git log).

## Files Created/Modified
- None (source). Scratch-only files (deleted with the branch): `.github/workflows/run-optimizer.yml` stub edits + ruff-formatted `01-PATTERNS.md`/`01-RESEARCH.md` on the scratch branch only.

## Task 1 Evidence — path decision with V0 citations

Branch input (01-01-SUMMARY.md V0 section, dispatch `50111671256`, HEAD `01358c3`): Live Contract Tests job conclusion **failure**, workflow conclusion **success**, `docs-site` artifact present (91091 bytes), `live-tests-log` present. Publish-trigger leg recorded **NOT-APPLICABLE from a feature branch** per human decision 2026-12-17 (`publish-pages.yml` `workflow_run` filters `branches: [main]`), explicitly not a failed leg. Per the plan's branch condition — fallback only if a proven leg failed — neither proven leg failed, so the **PRIMARY PATH** executed:

- `grep -n 'workflow_run.conclusion\|docs-site' .github/workflows/publish-pages.yml` → line 44 `github.event.workflow_run.conclusion == 'success'`, lines 77/83/90 docs-site artifact check/name (gate intact).
- `git diff --stat HEAD -- .github/workflows/publish-pages.yml` → empty (0 lines) [HEAD=0 EXPECT==0].
- This plan's dispatches A/B independently re-proved the same legs: red live job + green workflow + `docs-site` present (91084 / 91062 bytes).

## Task 2 Evidence — per-dispatch observations

| Dispatch | Run | HEAD | Live job | Workflow | Monitor-live | docs-site | Open live issues |
|----------|-----|------|----------|----------|--------------|-----------|------------------|
| A (injected fail) | 50113098864 | `8685951` | failure | success | skipped (ref guard) | 91084 bytes | 0 |
| B (injected fail) | 50113317860 | `8685951` | failure | success | skipped (ref guard) | 91062 bytes | 0 |
| C (injected pass) | 50113617171 | `f69542e` | success | success | skipped (ref guard) | 91087 bytes | 0 |

Caveat recorded, not hidden: because `monitor-live` requires `refs/heads/main`, the live issue open/update/close legs cannot exercise from a scratch branch — after A the count is 0 (not 1) and after C there is no issue to close. The lifecycle itself (create with FAILED nodeid + run URL, update-in-place preserving Started-failing, comment+close on recovery, skipped no-op) is proven offline in `tests/test_issue_monitor.py` (8 live-mode tests, all green) and its live proof is deferred to the first persistent live failure on main post-merge, already tracked in the phase `deferred-items.md` ("monitor-live issue leg" entry, re-confirmed here — not a failure). No main-branch dispatch was improvised and the ref guard was not tampered with on the scratch branch.

## Decisions Made
- Primary path over Pattern 6 fallback, decided solely by the recorded V0 values cited above (plan Task 1 branch condition).
- Off-main monitor legs recorded NOT-APPLICABLE/deferred rather than forced via guard edits or main dispatches (orchestrator instruction + 01-01 precedent).

## Deviations from Plan

### Orchestrator-directed deviation
**1. [Monitor-live live legs N/A off-main] A/B/C issue counts are 0/0/0, not 1/1/0**
- **Found during:** Task 2 precondition/dispatches.
- **Issue:** Plan acceptance expects dispatch A to leave exactly one open `live-contract-failure` issue, but `monitor-live` is guarded to `refs/heads/main` (Pitfall P3), so no issue can be created from the dispatchable feature/scratch branch carrying plans 01-01+01-03.
- **Fix:** Per dispatch instruction, kept the guard intact, recorded the skipped legs honestly (table above), relied on the offline lifecycle suite for create/update/close proof, and left the live proof to the first main runs post-merge (existing `deferred-items.md` entry). Task verify commands still pass (0 after C; never above 1 after B).
- **Files modified:** none (evidence-only).

### Pre-existing issue (scope boundary, not fixed)
**2. [Pre-existing] `ruff format --check .` fails on two planning markdown files**
- **Found during:** Task 2 full gate.
- **Issue:** `.planning/phases/01-baseline-live-contracts-repo-relocation/01-PATTERNS.md` and `01-RESEARCH.md` "would be reformatted" (2 files; 102 files already formatted) — committed before this plan, already logged in `deferred-items.md` during 01-01.
- **Fix:** None on the final branch (outside this plan's `files_modified`; scope-boundary rule). Scoped gate passes: `uv run ruff format --check scripts/aa_failure_issue.py tests/test_issue_monitor.py` → already formatted. Scratch dispatches formatted the two files on the scratch branch only so the runner test job could pass, exactly as in 01-01.
- **Files modified:** none on final branch.

**Total deviations:** 2 (1 orchestrator-directed evidence deviation, 1 pre-existing out-of-scope item). No Rule 1–3 auto-fixes were needed; the smoke exposed no wiring defect.

## Issues Encountered
- Remote `docs/discuss-phase-1` sat at `8620f0d` (01-01) while local HEAD was `da4bd78` (01-03 included) — scratch branch was cut from local HEAD so dispatches carried both prior plans; final local branch remains ahead of origin by the 01-03 commits (unchanged by this plan).
- Pre-existing untracked `.planning/research/.cache/` and `.planning/state.json` were present before execution and left untouched.
- No stubs found in final files (scratch stub fully deleted with its branch; scan for TODO/FIXME/placeholder patterns in plan-touched paths: clean). No skipped tests introduced.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- REQ-001 publish-safety half is settled on evidence: primary D-08 design confirmed twice (01-01 V0 + this plan's A/B), `publish-pages.yml` untouched, PR exit-4 neutrality intact.
- Outstanding post-merge proofs (already in `deferred-items.md`): first red-live scheduled main run proves the Publish Pages trigger leg; first persistent live failure on main proves the monitor-live issue lifecycle live. The two planning-md format failures must be fixed before merge or branch CI stays red on the format step.
- No blockers.

---
*Phase: 01-baseline-live-contracts-repo-relocation*
*Completed: 2026-12-17*

## Self-Check: PASSED

Claimed files exist (`01-02-SUMMARY.md` FOUND, untracked pending metadata commit; `publish-pages.yml`, `run-optimizer.yml`, `aa_failure_issue.py`, `pareto_check.py` untouched with 0-line diffs vs HEAD `da4bd78`); measured commits before==0 via the plan ledger (`da4bd78..HEAD`, docs/evidence-only plan — legitimate zero); scratch branch `scratch/01-02-smoke` confirmed deleted locally and on origin; dispatches A/B/C (50113098864, 50113317860, 50113617171) verified via jobs/artifacts APIs with issue counts 0/0/0.
