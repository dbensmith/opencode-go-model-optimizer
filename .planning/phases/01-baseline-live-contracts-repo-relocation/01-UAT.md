---
status: partial
phase: 01-baseline-live-contracts-repo-relocation
source: [01-01-SUMMARY.md, 01-02-SUMMARY.md, 01-03-SUMMARY.md, 01-VERIFICATION.md]
started: 2026-12-17T17:40:00Z
updated: 2026-12-17T21:18:38Z
---

## Current Test

[testing complete]

## Tests

### 1. First scheduled main run post-merge with a red Live Contract Tests job: check Publish Pages triggered for that run id and deployed its docs-site artifact
expected: Publish Pages workflow_run run exists for the Run Optimizer run and deploys despite the red live job (D-08 publish leg)
result: blocked
blocked_by: prior-phase
reason: "Standing post-merge watch on main (01-VERIFICATION.md truth #2, behavior-unverified); publish-pages.yml triggers only on main. UPDATE 2026-12-17: phase merged via PR #111 (main tip b2a67cc). Agent dispatch run 50159520078 on merged main: all jobs success; Publish Pages run 50159868419 log shows EVENT_RUN_ID=50159520078, downloaded its docs-site artifact, deploy success — trigger leg proven on merged code for the GREEN-live case. RED-live case still awaits a natural occurrence (cannot be fabricated without breaking live contracts); remains blocked until first main run with Live Contract Tests=failure still deploys."

### 2. First persistent live failure on main post-merge: confirm exactly one open live-contract-failure issue with FAILED lines + run URL; next passing run: confirm recovery comment + close
expected: Single issue open/update/close lifecycle observed live on main (D-02)
result: blocked
blocked_by: prior-phase
reason: "Standing post-merge watch on main (01-VERIFICATION.md truth #6, behavior-unverified); monitor-live requires refs/heads/main. UPDATE 2026-12-17: phase merged via PR #111. Agent dispatch run 50159520078 on merged main: Monitor live contract failures job executed SUCCESS (first live execution, healthy no-op; Live Contract Tests green so zero issues opened — correct). Open/update/close legs still await a natural persistent live failure on main; remains blocked until observed live."

### 3. [01-01-D1] Persistent live failure renders red Live Contract Tests job, workflow stays success, docs-site uploads, live-tests-log artifact present; fail-then-pass retry absorbed with job success
expected: Persistent live failure renders red Live Contract Tests job, workflow stays success, docs-site uploads, live-tests-log artifact present; fail-then-pass retry absorbed with job success
result: pass
source: automated
coverage_id: 01-01-D1

### 4. [01-01-D2] Generalized monitor lifecycle (live create/update/close/noop/skipped/single/empty) with AA behaviour unchanged and guardrail file untouched
expected: Generalized monitor lifecycle (live create/update/close/noop/skipped/single/empty) with AA behaviour unchanged and guardrail file untouched
result: pass
source: automated
coverage_id: 01-01-D2

### 5. [01-02-D1] Publish decoupling settled on V0 evidence: primary path, publish-pages.yml zero diff, conclusion gate intact, docs-site artifact gate unchanged
expected: Publish decoupling settled on V0 evidence: primary path, publish-pages.yml zero diff, conclusion gate intact, docs-site artifact gate unchanged
result: pass
source: automated
coverage_id: 01-02-D1

### 6. [01-02-D2] Repeated injected live failures keep workflow green with docs-site uploaded; clean dispatch green; zero live-contract-failure issues after each dispatch; push path no-op by job-if + offline skipped test
expected: Repeated injected live failures keep workflow green with docs-site uploaded; clean dispatch green; zero live-contract-failure issues after each dispatch; push path no-op by job-if + offline skipped test
result: pass
source: automated
coverage_id: 01-02-D2

### 7. [01-03-D1] Offline golden locks schema_version 1, plans order, exact go tiers (india-4/tango-free/tango-free/sierra-free), 14-key top-level set, and httpx+pydantic runtime deps on the frozen fixture
expected: Offline golden locks schema_version 1, plans order, exact go tiers (india-4/tango-free/tango-free/sierra-free), 14-key top-level set, and httpx+pydantic runtime deps on the frozen fixture
result: pass
source: automated
coverage_id: 01-03-D1

### 8. [01-03-D2] REQ-009 relocation verified-and-closed from the ogmodev/ogmo origin: zero old-slug hits, canonical ogmodev URLs, Pages html_url, origin-derived refresh URL, unchanged package identity, published schema_version, origin-less probe
expected: REQ-009 relocation verified-and-closed from the ogmodev/ogmo origin: zero old-slug hits, canonical ogmodev URLs, Pages html_url, origin-derived refresh URL, unchanged package identity, published schema_version, origin-less probe
result: pass
source: automated
coverage_id: 01-03-D2

## Summary

total: 8
passed: 6
issues: 0
pending: 0
skipped: 0
blocked: 2

## Gaps

[none yet]
