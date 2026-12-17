# Deferred Items — Phase 01

Discovered during plan 01-01 execution. Out of scope for that plan's tasks
(pre-existing or post-merge verification); tracked here so they are not lost.

## Pre-existing ruff format failures in planning markdown (branch CI)

- **Found during:** Plan 01-01 Task 3 (V0 smoke). The first scratch dispatch's
  `test / Test & Lint` job failed its format gate on two files committed by
  pre-execution planning commits (`2188ac1` and earlier), not by plan 01-01
  tasks 1–2: `.planning/phases/01-baseline-live-contracts-repo-relocation/01-PATTERNS.md`
  and `.planning/phases/01-baseline-live-contracts-repo-relocation/01-RESEARCH.md`
  (`uv run ruff format --check .` → "2 files would be reformatted, 97 files
  already formatted"; embedded Python blocks in the markdown are unformatted).
- **Impact:** `test` job (and therefore the whole branch CI) stays red on
  `docs/discuss-phase-1` until these two files are formatted
  (`uv run ruff format <files>`). On main the gate is green (files absent).
- **Disposition:** Not fixed in plan 01-01 (scope boundary: not caused by its
  tasks). Fix at the plan-level gate in 01-03 or before merge to main.

## Post-merge main-branch proofs still outstanding (by design)

- **Publish-trigger leg:** publish-pages.yml `workflow_run` filters
  `branches: [main]`, so the feature/scratch-branch V0 dispatches could not
  exercise it. Human decision (2026-12-17): recorded NOT-APPLICABLE from a
  feature branch, not failed. First scheduled main run after merge with a red
  Live Contract Tests job is the live proof that Publish Pages still deploys.
- **monitor-live issue leg:** `Monitor live contract failures` is guarded to
  `github.ref == 'refs/heads/main'` (Pitfall P3), so no `live-contract-failure`
  issue can be created from a branch dispatch. First persistent live failure
  on main post-merge proves the issue open/update leg end-to-end live;
  offline fake-gh tests cover the lifecycle meanwhile.
