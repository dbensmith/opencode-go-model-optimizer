# Phase 1: Baseline — Live Contracts & Repo Relocation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-17
**Phase:** 1-Baseline — Live Contracts & Repo Relocation
**Areas discussed:** Live-failure severity, Live job scope & coupling

---

## Live-failure severity

| Option | Description | Selected |
|--------|-------------|----------|
| Fail job, don't block publish | Remove continue-on-error so live-tests check goes red; optimize/publish stay independent (needs: test only) | ✓ |
| Keep non-blocking, visible only | Today's behaviour: warning + summary, job stays green | |
| Block publish on live failure | Make optimize need live-tests; strongest guarantee, upstream blip delays fresh picks | |

**User's choice:** Fail job, don't block publish (D-01)
**Notes:** Severity settles ownership of the signal without touching the optimize/publish path.

| Option | Description | Selected |
|--------|-------------|----------|
| Single labelled issue | One issue opened/updated while failing, closed on recovery; mirrors aa-failure | ✓ |
| Red check only, no issue | Failed scheduled check is the whole signal | |
| Run failure annotation only | ::error:: instead of ::warning::, still non-blocking | |

**User's choice:** Single labelled issue (D-02)
**Notes:** Lifecycle mirrors `aa-failure` (`scripts/aa_failure_issue.py` + `monitor-aa`).

| Option | Description | Selected |
|--------|-------------|----------|
| One in-job retry | Re-run pytest tests/live once; only second failure counts | ✓ |
| Fail immediately | First failure is the verdict | |
| No retry, issue auto-closes on next green | Fail fast; issue churn absorbs flake | |

**User's choice:** One in-job retry (D-03)
**Notes:** Transient upstream blips are indistinguishable from real contract breaks.

| Option | Description | Selected |
|--------|-------------|----------|
| Summary: failures list; log: artifact | Trimmed failures in step summary; full log as job artifact; issue lists failing tests | ✓ |
| Full log in summary (today) | Entire pytest output in GITHUB_STEP_SUMMARY | |
| Summary + issue both trimmed | No log artifact at all | |

**User's choice:** Summary trimmed, full log artifact (D-04)

---

## Live job scope & coupling

| Option | Description | Selected |
|--------|-------------|----------|
| Exactly -m live | REQ-001 verbatim; no browser check, no new deps | ✓ (via free-text) |
| -m live plus browser check | Add Playwright Chromium + console-hydration test to schedule | |
| All of tests/live, no marker filter | Whole directory unfiltered | |

**User's choice:** Free-text "Ponytail skill this" — confirmed as ponytail-minimal: exactly `OCGO_LIVE=1 uv run pytest tests/live -m live`, no browser, no new deps, shortest diff; ponytail lens applies phase-wide (D-05)
**Notes:** User confirmed the reflected interpretation before it was locked.

| Option | Description | Selected |
|--------|-------------|----------|
| Keep schedule + manual | Piggyback in run-optimizer.yml (cron 0 */2 * * * + workflow_dispatch) | ✓ |
| Schedule only | Drop workflow_dispatch from live-tests | |
| Separate workflow + own cron | Independent live-tests workflow file | |

**User's choice:** Keep schedule + manual (D-06)

| Option | Description | Selected |
|--------|-------------|----------|
| New small script, same pattern | scripts/live_failure_issue.py modeled on aa_failure_issue.py | |
| Generalize aa_failure_issue.py | One parameterized monitor for both issues | ✓ |
| Inline gh calls in YAML | Untestable logic in workflow steps | |

**User's choice:** Generalize aa_failure_issue.py (D-07) — chosen over the recommended new-script option; existing test_aa_failure_issue.py guards aa-failure behaviour.

| Option | Description | Selected |
|--------|-------------|----------|
| Decouple in publish-pages | Deploy based on optimize job conclusion via jobs API | |
| Job-level continue-on-error | One-line move; publish-pages untouched; must verify check still renders red | ✓ (via free-text) |
| Separate live workflow after all | Own workflow file; reverses D-06 pick | |

**User's choice:** Free-text "Ponytail" — confirmed: job-level continue-on-error, researcher/planner empirically verifies red-check + green-workflow behaviour, publish-pages decoupling only as fallback (D-08)
**Notes:** The catch prompting this question: publish-pages.yml deploys only on workflow conclusion == 'success', so a red live-tests job inside run-optimizer.yml would otherwise block that cycle's deploy.

---

## the agent's Discretion

- Relocation proof depth (one-off verification vs standing CI guard) — not selected for discussion; ponytail default noted in CONTEXT.md
- Fixture-refresh URL default (canonical ogmo.dev vs fork-friendly github.io derivation) — not selected
- Baseline freeze method (golden fixture tiers vs key-set/schema_version lock vs both) — not selected
- Small mechanics: issue label name, trimmed-failure extraction method, retry shell shape, log artifact name/retention

## Deferred Ideas

- Browser console-hydration check on the schedule — revisit if console-scrape breakage escapes the -m live suite
- Separate live-tests workflow with its own cron — revisit if piggyback coupling causes real pain
- publish-pages.yml per-job decoupling — D-08 fallback only, triggered if job-level continue-on-error verification fails
