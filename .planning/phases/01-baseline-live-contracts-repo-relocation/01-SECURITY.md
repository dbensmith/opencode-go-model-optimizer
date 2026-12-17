---
phase: "01"
slug: "baseline-live-contracts-repo-relocation"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-17"
---

# Phase 01 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| workflow env → monitor script | Test-failure text and run URL cross from CI env into a GitHub issue body | Trimmed FAILED/ERROR nodeid lines (no secrets) |
| CI token → GitHub API | `gh` calls with the job token; monitor-live is the only job gaining `issues: write` | Job-scoped GITHUB_TOKEN, least-privilege perms |
| pytest output → job artifact | `out/live-tests.txt` leaves the runner as the `live-tests-log` artifact | Pytest output only; job-scoped, never published to Pages |
| workflow_run event → publish-pages | Completed-run metadata decides whether a deploy is attempted | Conclusion + artifact-existence signals |
| docs-site artifact → Pages deploy | Artifact presence is the last-good protection signal | Built site bundle from optimizer-success cycles only |
| published snapshot → fixture golden | Frozen fixture is the trust anchor; a silent refresh would move the baseline | Frozen JSON fixture, reviewed commits only |
| git origin → refresh URL derivation | Remote string shapes the fetch URL; must never inject a hardcoded trust root | Origin-derived URL only; origin-less fails loudly |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-01-01 | Tampering | monitor-live env → run: shell / issue body (scripts/aa_failure_issue.py) | medium | mitigate | All dynamic values via env: block only (run-optimizer.yml:484-492); issue bodies via stdin `--body-file -` (`_gh` helper, aa_failure_issue.py:180,189); LIVE_FAILURES is trimmed FAILED-nodeid list only | closed |
| T-01-02 | Elevation | monitor-live job token (.github/workflows/run-optimizer.yml) | medium | mitigate | Least privilege cloned from monitor-aa: `contents: read` + `issues: write` only, 5-minute timeout (run-optimizer.yml:474-477); live-tests stays key-less | closed |
| T-01-03 | Information disclosure | live-tests-log artifact (out/live-tests.txt) | low | mitigate | Pytest output only — no env dumps/secrets; artifact path `out/live-tests.txt` (run-optimizer.yml:138), outside `out/site/` publish tree, job-scoped | closed |
| T-01-04 | Tampering | publish-pages.yml deploy gate | high | mitigate | Deploy only when docs-site artifact exists for the run id (`has_artifact` gates publish-pages.yml:87,96,104; uploads solely on optimizer_status==0); conclusion gate `workflow_run.conclusion == 'success'` intact (publish-pages.yml:44); file byte-untouched this phase (diff vs pre-phase eb6e8b183 = 0 lines) | closed |
| T-01-05 | Tampering | monitor-live trigger scope (run-optimizer.yml) | low | mitigate | Job `if` restricts to schedule/workflow_dispatch on main (run-optimizer.yml:467-470); script no-ops on skipped/empty LIVE_STATUS (offline suite green) | closed |
| T-01-06 | Tampering | tests/fixtures/live_snapshot.json refresh path (scripts/refresh_test_fixtures.py) | low | mitigate | Refresh only as deliberate reviewed commit (fixture + golden together); CI never refreshes (golden has no fetch path); rename map raises KeyError on unmapped models (refresh_test_fixtures.py:131) | closed |
| T-01-07 | Information disclosure | REQ-009 verification commands (gh api pages, curl select.json) | low | accept | Read-only public-endpoint queries; recorded outputs are URLs/counts/schema_version only — no tokens/env values. See Accepted Risks Log | closed |
| T-01-SC | Tampering | package installs | high | mitigate | No installs this phase: no new actions/deps; pyproject runtime deps locked to exactly {httpx, pydantic} by deps-lock test (test_baseline_golden.py:143, passing in 422-test suite); pre-existing pins only per RESEARCH audit | closed |

*Status: open · closed · open — below {block_on} threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-01 | T-01-07 | REQ-009 verification used read-only public-endpoint queries (`gh api` Pages, published select.json); recorded outputs contain only URLs, counts, and schema_version — no tokens, env values, or sensitive data cross this boundary. Nothing sensitive to disclose. | Phase 01 plan (01-03 threat_model, accept disposition) | 2026-12-17 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-17 | 8 | 8 | 0 | gsd-secure-phase (orchestrator, L1 grep-depth; threats_open 0 + plan-time register + ASVS 1 short-circuit per workflow Step 3) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-17
