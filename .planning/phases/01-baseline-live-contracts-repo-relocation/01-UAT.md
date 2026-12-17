---
status: testing
phase: 01-baseline-live-contracts-repo-relocation
source: [01-VERIFICATION.md]
started: 2026-12-17T17:40:00Z
updated: 2026-12-17T17:40:00Z
---

## Current Test

number: 1
name: First scheduled main run post-merge with a red Live Contract Tests job: check Publish Pages triggered for that run id and deployed its docs-site artifact
expected: |
  Publish Pages workflow_run run exists for the Run Optimizer run and deploys despite the red live job (D-08 publish leg)
awaiting: user response

## Tests

### 1. First scheduled main run post-merge with a red Live Contract Tests job: check Publish Pages triggered for that run id and deployed its docs-site artifact
expected: Publish Pages workflow_run run exists for the Run Optimizer run and deploys despite the red live job (D-08 publish leg)
result: [pending]

### 2. First persistent live failure on main post-merge: confirm exactly one open live-contract-failure issue with FAILED lines + run URL; next passing run: confirm recovery comment + close
expected: Single issue open/update/close lifecycle observed live on main (D-02)
result: [pending]

## Summary

total: 2
passed: 0
issues: 0
pending: 2
skipped: 0
blocked: 0

## Gaps

