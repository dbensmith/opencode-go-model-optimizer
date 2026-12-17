# Phase 1: Baseline — Live Contracts & Repo Relocation - Research

**Researched:** 2026-12-17
**Domain:** GitHub Actions workflow hardening (scheduled live-contract job), issue-monitor script generalization, repo-relocation verification, baseline JSON invariants
**Confidence:** HIGH on repo state, stack, and publish-gate mechanics; MEDIUM on D-08(a) red-check rendering (docs silent — empirical smoke specified); HIGH on D-08(b) workflow-conclusion semantics (official docs verbatim)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** A live contract failure **fails the `live-tests` job** (remove the step-level `continue-on-error: true` behaviour as the failure-swallowing mechanism) but does **not** block `optimize` or publishing. `optimize` stays independent (`needs: test` only); the last-good Pages deploy is untouched until the contract is fixed. Replaces today's visible-but-green-only warning.
- **D-02:** A failing live-tests job also **opens/updates a single tracked GitHub issue** while the failure persists and **closes it with a comment on recovery** — same lifecycle as the existing `aa-failure` issue (`scripts/aa_failure_issue.py` + `monitor-aa` job). One issue, updated in place, never one-per-run.
- **D-03:** The live-tests step gets **one in-job retry**: re-run `pytest tests/live` once on failure; only a second failure fails the job / opens the issue. Absorbs transient upstream blips (network, 5xx) that are indistinguishable from a real contract break; issue lifecycle closes on recovery.
- **D-04:** Failure signal content: the **step summary gets the trimmed failure list** (failed test names + short assertion errors, scannable); the **full `out/live-tests.txt` log uploads as a job artifact**; the tracked issue links the run and lists the failing tests.
- **D-05:** The scheduled job runs **exactly** `OCGO_LIVE=1 uv run pytest tests/live -m live` (REQ-001 verbatim). The browser-gated console-hydration test (`OCGO_BROWSER=1` + Playwright, `tests/live/test_console_hydration.py`) is **not** added to the schedule — no Playwright install, no new dev-dependency surface in CI. — **Reversibility:** reversible — adding the browser check later is an additive CI step.
- **D-06:** Triggers unchanged: `live-tests` stays piggybacked inside `run-optimizer.yml` on **schedule (`0 */2 * * *`) or `workflow_dispatch`**. No separate workflow file, no independent cron. Manual dispatch remains a free on-demand live check.
- **D-07:** The live-failure issue logic goes into a **generalized monitor script**: generalize `scripts/aa_failure_issue.py` into one parameterized monitor serving both `aa-failure` and the new live-contract issue (user choice over a separate new script). The existing offline suite (`tests/test_aa_failure_issue.py`) is the guardrail: aa-failure behaviour must stay identical apart from parameterization. — **Reversibility:** costly — the generalization touches the validated aa-failure path; undoing means re-splitting the script and re-verifying both monitors.
- **D-08:** Decouple the red live check from publishing with **job-level `continue-on-error` on the `live-tests` job** (ponytail one-line move from step level): a failed live-tests job must still render as a failed check, while the Run Optimizer workflow conclusion stays `success` so the existing `publish-pages.yml` gate (`workflow_run.conclusion == 'success'`) still deploys that cycle's `optimize` output. `publish-pages.yml` should not need changes. **Researcher/planner MUST empirically verify** that a job-level `continue-on-error` failure (a) renders the check red and (b) leaves the workflow conclusion green; the fallback if either fails is decoupling inside `publish-pages.yml` by checking the `optimize` job's own conclusion for the run id.

### the agent's Discretion

Two gray areas were identified but **not selected** for discussion; downstream agents decide within these bounds:

- **Relocation proof depth (REQ-009):** spot-check during discuss already confirmed `git grep dbensmith` over tracked `README.md`/`docs/`/`scripts/` returns zero hits and canonical `https://ogmo.dev/ogmo/…` URLs are in place. Agent decides: one-off verification (grep + Pages deploy check + fixture refresh from new origin in the phase PR) vs a standing CI guard. Ponytail default: one-off verification unless the planner finds a near-free standing check.
- **Fixture-refresh URL default:** `scripts/refresh_test_fixtures.py` already derives the snapshot URL from `origin` (`_pages_snapshot_url` → `https://<owner>.github.io/<repo>/snapshot.json`, overridable via `OGMO_SNAPSHOT_URL`). Agent decides whether the canonical `ogmo.dev` form should become a default for this repo or the fork-friendly derivation stays (with the redirect documented). No hardcoded owner string either way.
- **Baseline freeze method (success criterion 4):** how later phases prove "paid-tier picks unchanged, `schema_version: 1`" despite live catalogue drift — golden test on the renamed fixture (`tests/fixtures/live_snapshot.json`) tiers, a key-set/`schema_version` lock on published `select.json`, or both; plus where the golden lives and how it is refreshed (`scripts/refresh_test_fixtures.py` rename map). Agent/planner decides; must not require fake catalogue stability.
- Small mechanics left to planner: issue label name (suggest `live-contract-failure`), how the trimmed failure list is extracted (e.g. pytest short-summary `-rf` vs parsing `out/live-tests.txt`), exact retry shell shape, artifact name/retention for the live log.

### Deferred Ideas (OUT OF SCOPE)

- **Browser console-hydration check on the schedule** (`OCGO_BROWSER=1`, Playwright): rejected for Phase 1 (D-05); revisit only if console-scrape breakage escapes the `-m live` suite in practice.
- **Separate live-tests workflow with its own cron**: rejected for Phase 1 (D-06/D-08 ponytail pick); revisit if piggyback coupling causes real pain.
- **Decoupling inside `publish-pages.yml`** (per-job conclusion via API): held as D-08 fallback only, not planned work unless job-level `continue-on-error` verification fails.

</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| REQ-001 | Scheduled `run-optimizer.yml` executes `OCGO_LIVE=1 uv run pytest tests/live -m live`; failures surface in job summary, transient AA exit `4` neutral, failed run never replaces last-good Pages deploy; `uv run ruff check` + `uv run pytest` pass with zero regressions | D-08 verdict (§Summary box + Pattern 1), retry/summary/artifact patterns (Patterns 2–4), generalized monitor (Pattern 5), pitfalls P1–P3, Validation Architecture rows V1–V3 |
| REQ-009 | Verify-and-close `ogmodev/ogmo` relocation: canonical `https://ogmo.dev/ogmo/…` URLs, zero `dbensmith` refs in tracked `README.md`/`docs/`/`scripts/`, Pages deploy from new origin, origin-derived fixture refresh (no hardcoded `SNAPSHOT_URL`); package/CLI/module names unchanged | Relocation evidence (§Architecture, this session: `git grep dbensmith` zero hits, Pages `html_url`, origin-derived resolver read verbatim), one-off verification plan (discretion item), Validation row V4 |

</phase_requirements>

## Summary

Phase 1 is a **harden-in-place** phase: every surface already exists (the `live-tests` job runs the exact REQ-001 command today, the `aa-failure` monitor lifecycle works and is offline-tested, the relocation bulk already landed via PR #109 `826ba81`, and `scripts/refresh_test_fixtures.py` is already origin-derived). The work is four small, coupled edits — move `continue-on-error` from step to job level on `live-tests`, add one in-job retry, trim the summary to the failed-test list while uploading the full log as an artifact, and generalize `scripts/aa_failure_issue.py` into a parameterized monitor driven by a new `monitor-live` job — plus one-off relocation verification and a fixture-based baseline golden. No ranking, JSON-shape, or dependency changes (binding invariants).

> ### D-08 verdict (KEY RESEARCH QUESTION) — read this before planning
>
> **(b) Workflow conclusion stays `success`: VERIFIED [CITED].** Official GitHub workflow-syntax docs, `jobs.<job_id>.continue-on-error`: *"Prevents a workflow run from failing when a job fails. Set to `true` to allow a workflow run to pass when this job fails."* [CITED: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idcontinue-on-error] Therefore `github.event.workflow_run.conclusion == 'success'` in `publish-pages.yml` (`.github/workflows/publish-pages.yml:42-44`, read verbatim this session: `github.event.workflow_run.conclusion == 'success'`) still holds when only `live-tests` fails, and the deploy proceeds. `publish-pages.yml` needs **no change** under the primary plan.
>
> **(a) Job/check renders red: MEDIUM — docs are silent for job level; empirical smoke REQUIRED as a plan task.** For steps, docs define the split explicitly: *"When a `continue-on-error` step fails, the `outcome` is `failure`, but the final `conclusion` is `success`."* [CITED: https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#steps-context] No equivalent sentence exists for jobs; the `needs.<job_id>.result` values are only enumerated as *"`success`, `failure`, `cancelled`, or `skipped`"* [CITED: same contexts page, `needs` context]. Two readings are possible: (i) the job check-run conclusion is `failure` (red) while the *workflow run* conclusion is rescued to `success` — the matrix use-case in the docs ("allow specific jobs in a job matrix to fail without failing the workflow run" [CITED: workflow-syntax, jobs.<job_id>.continue-on-error example]) implies the failed matrix job is still visibly failed; (ii) the job conclusion is also rewritten to `success`, making the check green and violating D-08(a)/D-01 literally. **Planner MUST include a Wave-0 smoke task** (§Validation Architecture V0): land the one-line move, dispatch once with a deliberately failing live step (temporary `exit 1` injection or `workflow_dispatch` on a scratch branch — never on the scheduled path), then assert via `gh api repos/ogmodev/ogmo/actions/runs/<id>/jobs` that the `Live Contract Tests` job `conclusion == "failure"` **and** `gh run view <id> --json conclusion` `== "success"`, **and** that `Publish Pages` triggered. If (a) fails (job green), visibility is still satisfied in spirit by the D-02 issue + D-04 summary — but D-08 says fallback then: **per-job conclusion check in `publish-pages.yml`** (specified concretely in Pattern 6). Do not plan both paths; plan the smoke, then branch.

**Primary recommendation:** Move `continue-on-error: true` from the live-tests **step** to the **job** (one line), add a single bash retry loop with `PIPESTATUS` capture (Pitfall P1 — today's `| tee || status=$?` masks pytest's exit code), extract the trimmed list with pytest `-rf` (verified format below), upload `out/live-tests.txt` via the already-used `actions/upload-artifact@v7`, generalize the issue monitor behind env parameters keeping `tests/test_aa_failure_issue.py` green unmodified in behaviour, and close REQ-009 with one-off verification commands (no standing guard — ponytail default). Baseline freeze = golden test on the renamed fixture snapshot (both methods combined, §Pattern 7).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Live contract execution (`pytest tests/live -m live`) | CI job (`live-tests` in `run-optimizer.yml`) | — | Scheduled/manual only (D-06); must stay out of `optimize.needs` so a red check cannot block publish (D-01) |
| Failure visibility (red check) | CI job conclusion (`live-tests` + job-level `continue-on-error`) | Step summary + artifact | D-01/D-08(a): the *job* is the signal surface; summary/artifact are evidence, not the gate |
| Failure tracking (single issue lifecycle) | New `monitor-live` job → generalized monitor script | `monitor-aa` job (existing) | Mirrors `monitor-aa` exactly (D-02/D-07); `always()` + `needs` outputs because a failing job must still run the monitor |
| Publish gating (last-good protection) | `publish-pages.yml` (`workflow_run.conclusion == 'success'`) + `optimize` artifact gate (`optimizer_status == '0'`) | — | Already-validated structural gates (PROJECT.md); Phase 1 must not regress either — D-08 exists solely to keep the first gate green despite a red live check |
| Transient AA neutrality (exit `4`) | PR-side `scripts/pareto_check.py` check run (existing, untouched) | `monitor-aa` issue (existing) | REQ-001/SC2: exit `4` ⇒ neutral check on PRs, real failure (`1`) fails; Phase 1 changes neither |
| Relocation truth (canonical URLs, fixture refresh) | Repo surfaces (`README.md`/`docs/`) + `scripts/refresh_test_fixtures.py` origin derivation | GitHub Pages settings (`ogmo.dev` custom domain) | Verified this session; one-off proof, no new runtime surface |

## Standard Stack

**No new dependencies of any kind** (runtime or dev). Verbatim runtime deps from `pyproject.toml:17-20` (read this session): `"httpx>=0.28.1,<1"`, `"pydantic>=2.12.0,<3"`. Dev group verbatim (`pyproject.toml:30-35`): `playwright>=1.65.2,<2`, `pytest>=9.0.0`, `pytest-cov>=7.1.0`, `ruff>=0.15.0` — Playwright stays unused on the schedule (D-05). Workflow actions already in use: `actions/checkout@v7`, `actions/upload-artifact@v7` (`.github/workflows/run-optimizer.yml:374`, `name: docs-site`, `retention-days: 1` — read verbatim this session), `actions/cache/{restore,save}@v6`, `actions/configure-pages@v6` [VERIFIED: .github/workflows/run-optimizer.yml:76,374].

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| pytest | `>=9.0.0` (dev, pinned in `pyproject.toml:32`) | Live contract suite (`-m live`, 12 tests collected this session) | Existing suite; `-rf` short-summary is built-in (probe-verified below) — no plugin needed |
| GitHub Actions job-level `continue-on-error` | platform feature | Decouple red check from workflow conclusion (D-08) | Officially documented semantics (quoted in Summary) |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `actions/upload-artifact@v7` | already used (`run-optimizer.yml:374`) | Upload `out/live-tests.txt` as job artifact (D-04) | New step in `live-tests` job only; mirror the `docs-site` shape |
| `gh` CLI | system (`gh version 2.106.1` this session) | Monitor script issue create/edit/close | Existing `_gh()` helper in `scripts/aa_failure_issue.py:24-25` verbatim: `subprocess.run(["gh", *args], input=body, capture_output=True, text=True, check=False)` [VERIFIED: scripts/aa_failure_issue.py:24-25] |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Job-level `continue-on-error` (D-08 primary) | Per-job conclusion API check in `publish-pages.yml` | Fallback only (Pattern 6): more moving parts, touches the publish gate — ponytail says verify first, escalate only on failure |
| pytest `-rf` summary lines | Parsing `out/live-tests.txt` FAILURES section, or `--junitxml` + `xml` parse | `-rf` is one flag, format probe-verified; junitxml adds a file+parser for zero extra signal at 12-test scale |
| Generalized monitor (D-07) | Second script `scripts/live_failure_issue.py` copy | Explicitly rejected by user (D-07); generalization is env-parameterized, ~same line count |

**Installation:** none. **Version verification:** `uv run python -c` tomllib read of `pyproject.toml` this session returned `['httpx>=0.28.1,<1', 'pydantic>=2.12.0,<3']` [VERIFIED: pyproject.toml:17-20]; `uv run pytest tests/live -m live --collect-only -q` → `12/19 tests collected (7 deselected)` [VERIFIED: this session].

## Package Legitimacy Audit

This phase installs **nothing**. The seam check on the two pre-existing runtime deps returned `[SUS]` (`too-new`, `unknown-downloads`) — a heuristic artefact (fresh release timestamps 2026-11, no download stats exposed); both are long-established packages pinned since before v0.1 and are **not** installed or changed by this phase.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| httpx | PyPI | existing pin `>=0.28.1,<1` | unknown to seam | github.com/encode/httpx | [SUS — seam heuristic] | Not touched this phase; no checkpoint needed (pre-existing, unchanged) |
| pydantic | PyPI | existing pin `>=2.12.0,<3` | unknown to seam | github.com/pydantic/pydantic | [SUS — seam heuristic] | Not touched this phase; no checkpoint needed (pre-existing, unchanged) |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** httpx, pydantic (seam heuristic only; pre-existing pins, zero phase action)
**New packages this phase:** none — `actions/upload-artifact@v7` is an action already in the workflows, not a package install.

## Architecture Patterns

### System Architecture Diagram

```text
schedule (0 */2 * * *) / workflow_dispatch / push(main)
        │
        ▼
run-optimizer.yml
 ├─ test (reusable ci.yml) ──✓ gate──► optimize (needs: test ONLY, D-01)
 │                                        │ optimizer_status==0 ?
 │                                        ├─ yes ─► upload docs-site artifact
 │                                        └─ no  ─► fail step exit 1, NO artifact
 ├─ live-tests (schedule/dispatch only, job-level continue-on-error D-08)
 │    pytest tests/live -m live ──fail──► ONE retry (D-03)
 │    ├─ pass ─► job success
 │    └─ fail ─► trimmed -rf list → $GITHUB_STEP_SUMMARY (D-04)
 │              full out/live-tests.txt → job artifact (D-04)
 │              job conclusion RED (D-08a, smoke-verified) ──┐
 ├─ monitor-aa (always(), needs: optimize) ─► aa-failure issue  │
 └─ monitor-live (always(), needs: live-tests) ─► live issue ◄─┘ (D-02)
        │
        ▼  workflow_run completed
publish-pages.yml: if conclusion == 'success' (D-08b ✓ even when live red)
        └─► deploy docs-site ──► https://ogmo.dev/ogmo/select.json (last-good preserved on real failure)
PR path (untouched): pr-ci.yml optimizer exit 4 ─► pareto_check.py NEUTRAL check; exit 1 ─► failure
```

### Recommended Project Structure
```text
.github/workflows/run-optimizer.yml   # live-tests job hardening + monitor-live job (only workflow edited on primary path)
scripts/aa_failure_issue.py           # generalized → parameterized monitor (D-07); rename optional, keep path to avoid churn
tests/test_aa_failure_issue.py        # guardrail — must pass unchanged-in-behaviour (D-07)
tests/test_issue_monitor.py  (new, optional) # live-mode parameter tests; or extend existing file
tests/fixtures/live_snapshot.json     # baseline golden source (already renamed; refresh via origin URL)
README.md / docs/                     # REQ-009 verification only (already canonical this session)
```

### Pattern 1: Job-level `continue-on-error` move (D-08 primary)
**What:** Delete `continue-on-error: true` from the `Run live contract tests` **step** (`.github/workflows/run-optimizer.yml:82`, verbatim: `continue-on-error: true`) and add it at **job** level on `live-tests`. Today's step verbatim (`run-optimizer.yml:81-97`): `uv run pytest tests/live -m live 2>&1 | tee out/live-tests.txt || status=$?` … `exit "$status"` [VERIFIED: .github/workflows/run-optimizer.yml:81-97]. `optimize` keeps `needs: test` only (`run-optimizer.yml:100` verbatim: `needs: test`) [VERIFIED: .github/workflows/run-optimizer.yml:99-101].
**When to use:** Always (primary path). **Planner task:** the move + the V0 smoke (§Validation) in the same plan; smoke result decides Pattern 6 fallback.

### Pattern 2: One in-job retry with pipefail-safe capture (D-03)
**What:** Bash loop in the existing step: run pytest, capture `PIPESTATUS[0]`, on failure re-run once (append attempt-2 output to the same log file), exit with the *second* attempt's status. Only the second failure fails the job/opens the issue.
**Example (shape; names verbatim from current step):**
```bash
mkdir -p out
status=0
uv run pytest tests/live -m live -rf 2>&1 | tee out/live-tests.txt || status=${PIPESTATUS[0]}
if [[ "$status" -ne 0 ]]; then
  echo "::warning::Live contract tests failed on first attempt; retrying once."
  uv run pytest tests/live -m live -rf 2>&1 | tee -a out/live-tests.txt || status=${PIPESTATUS[0]}
fi
# summary + artifact steps follow (Patterns 3-4); exit "$status" LAST, after upload step
```
**Why `PIPESTATUS`:** Pitfall P1 — locally probe-verified `false | tee f; echo $?` prints `0` while `PIPESTATUS` is `1 0` [VERIFIED: this session, bash 5.2.37]. Today's `|| status=$?` captures `tee`'s code; whether the hosted runner's default bash enables `pipefail` (ci.yml sets it explicitly per step, `ci.yml:30` verbatim `set -o pipefail` [VERIFIED: .github/workflows/ci.yml:26-31]) is not documented in-repo — `PIPESTATUS[0]` is correct under both.

### Pattern 3: Trimmed failure list via pytest `-rf` (D-04, discretion item)
**What:** Add `-rf` to the pytest invocation; the log's `short test summary info` section then contains one `FAILED <nodeid>` line per failure — probe-verified this session: `FAILED ../../../../../../tmp/opencode/probe/test_probe.py::test_fail_example` [VERIFIED: this session]. Extract with `grep '^FAILED ' out/live-tests.txt` into `$GITHUB_STEP_SUMMARY` under `## Live contract tests` (keeping today's heading, `run-optimizer.yml:90` verbatim: `echo "## Live contract tests"` [VERIFIED: .github/workflows/run-optimizer.yml:89-92]). Short assertion errors: `-rf` lines carry nodeids only; the one-line failure messages live in the `FAILURES` section — for the summary, nodeid list + final `N failed` count line is the ponytail trim; full detail is in the artifact. Junitxml rejected (§Alternatives).
**When to use:** Summary step only. Issue body (Pattern 5) reuses the same extracted list.

### Pattern 4: Full-log artifact upload (D-04)
**What:** Separate step after the pytest step, `if: always() && hashFiles('out/live-tests.txt') != ''` (mirror the `docs-site` gate shape, `run-optimizer.yml:373` verbatim: `if: always() && steps.optimizer.outputs.optimizer_status == '0' && hashFiles('out/site/_home.md') != ''` [VERIFIED: .github/workflows/run-optimizer.yml:372-378]), `uses: actions/upload-artifact@v7`, `name: live-tests-log`, `path: out/live-tests.txt`, `retention-days: 7` (planner discretion; `docs-site` uses 1 — logs earn slightly longer). **Critical:** because the job must fail on second-attempt failure, the upload step MUST come before the failing exit — either the pytest step is `continue-on-error: true` *at step level within the job* with a final explicit fail step (the ci.yml house pattern: steps `continue-on-error` + `Fail if any CI check failed`, `ci.yml:110-114` verbatim condition `steps.format.outcome != 'success' || …` [VERIFIED: .github/workflows/ci.yml:110-114]), **or** pytest+summary+upload all live in one `run:` block ending in `exit "$status"`. Ponytail pick: single `run:` block (today's shape) + upload step with `if: always()` placed before a tiny final `exit` step. Planner chooses; invariant: artifact exists on failure runs.

### Pattern 5: Generalized parameterized issue monitor (D-07)
**What:** One script, env-selected mode. Current constants verbatim (`scripts/aa_failure_issue.py:18-21`): `LABEL = "aa-failure"`, `TITLE = "Artificial Analysis intelligence data is stale"`, `STARTED_MARKER = "**Started failing**:"`, `HEALTHY_SOURCES = {"aa_live", "aa_cache"}` [VERIFIED: scripts/aa_failure_issue.py:18-21]. Generalization design (planner owns exact shape):
- Mode env, e.g. `MONITOR_MODE=aa|live` (default `aa` — preserves today's `monitor-aa` invocation `python3 scripts/aa_failure_issue.py`, `run-optimizer.yml:414` verbatim [VERIFIED: .github/workflows/run-optimizer.yml:404-414], with zero workflow change for the AA path).
- Per-mode triple `(label, title, healthy_predicate)`: aa → (`aa-failure`, existing TITLE, `BENCHMARK_SOURCE in HEALTHY_SOURCES`); live → (`live-contract-failure` [discretion-suggested label], title e.g. `"Live contract tests are failing"`, healthy iff `LIVE_TESTS_STATUS == "success"` — i.e. `needs.live-tests.result`/`outcome`… see Pitfall P4).
- Live failure payload env: `LIVE_FAILURES` (the `-rf` trimmed list, multiline-safe via heredoc output like `benchmark_error<<EOF` shape at `run-optimizer.yml:228-230` [VERIFIED: .github/workflows/run-optimizer.yml:226-235]), `RUN_URL` (existing env name, `run-optimizer.yml:409` verbatim: `RUN_URL: ${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}` [VERIFIED: .github/workflows/run-optimizer.yml:404-414]).
- Shared lifecycle code unchanged: `_open_issue()` (list by label), `_started_failing()` (keeps original timestamp), comment+close on healthy, label-create with `--color d73a4a` (aa) / distinct color for live (planner picks). Body builder becomes per-mode template; AA body bytes must stay identical — guarded by existing tests.
- New `monitor-live` job mirrors `monitor-aa` (`run-optimizer.yml:388-399`: `needs`, `if: always() && github.ref == 'refs/heads/main' && (schedule|dispatch|push)`, `permissions: issues: write` [VERIFIED: .github/workflows/run-optimizer.yml:388-399]) with `needs: live-tests` and the schedule/dispatch condition (live job doesn't run on push — monitor must not fire then either; on push `needs.live-tests.result == 'skipped'` must be a no-op or excluded by the `if`).
- Guardrail: `tests/test_aa_failure_issue.py` (4 tests, probe-verified passing this session) must pass **unmodified**; new live-mode tests added alongside (same `_record` fake-`gh` harness, `tests/test_aa_failure_issue.py:18-28`).

### Pattern 6: FALLBACK — per-job conclusion check in `publish-pages.yml` (only if V0 smoke fails)
**What:** Change `package` job `if:` (`publish-pages.yml:42-44`) to drop the workflow-conclusion requirement to `github.event.event.workflow_run.id != ''` (any completed run), then in `Resolve source run` add an API check: `gh api "repos/${GH_REPO}/actions/runs/${run_id}/jobs" --jq '[.jobs[] | select(.name=="Run Optimizer & Publish Site") | .conclusion] | first'` must be `success`, else `has_artifact=false` + notice (or exit 1). Job display name verbatim: `name: Run Optimizer & Publish Site` (`run-optimizer.yml:101`) [VERIFIED: .github/workflows/run-optimizer.yml:99-101]. Selecting by `name` is brittle; prefer matching the `optimize` job by its artifact presence (already checked: `docs-site` artifact exists only when `optimizer_status == '0'`, `run-optimizer.yml:373`) — i.e. on fallback, gate = artifact-exists (already implemented, `publish-pages.yml:76-84` verbatim jq `.artifacts[] | select(.name == "docs-site")` [VERIFIED: .github/workflows/publish-pages.yml:76-84]). **Planner note:** if fallback triggers, the minimal change is only the `if:` condition (deploy iff `docs-site` artifact present for that run id); the existing artifact check already implements last-good protection. Specify in plan; do not build unless smoke fails.

### Pattern 7: Baseline freeze — fixture golden + schema lock (discretion item, SC4)
**What (both, combined):** (a) Offline golden: run `select` on `tests/fixtures/live_snapshot.json` (already NATO-renamed, `schema_version: 4` snapshot — probe-verified this session) with the publish flags (`--all-profiles --format json --explain --top-n 3 --allow-global-region --allow-free-training`, mirroring `run-optimizer.yml:273-275` [VERIFIED: .github/workflows/run-optimizer.yml:272-275]) and assert `schema_version == 1` + exact `plans.go.tiers` (probe values: `{'heavy': 'opencode-go/india-4', 'balanced': 'opencode-go/tango-free', 'light': 'opencode-go/tango-free', 'free': 'opencode-go/sierra-free'}`, `plans` keys `go/go-plus/go-teams` [VERIFIED: this session]). Lives as a new offline test (e.g. `tests/test_baseline_golden.py`); refresh path = `scripts/refresh_test_fixtures.py` (rename map `RENAMES`, `scripts/refresh_test_fixtures.py:77-115` [VERIFIED]) — refresh only as a deliberate, reviewed commit, never in CI. (b) Key-set lock: assert top-level key set of `select.json` equals the probe-observed set `{excluded, explanations, fallbacks, generated_at, intelligence_fetched_at, names, opencode_fetched_at, plan, plans, profiles, schema_version, settings, snapshot, tiers}` [VERIFIED: this session] — additive-only guard for Phases 2–6.
**Caveat:** fixture tiers are deterministic *given the fixture*; live catalogue drift does not move them (fixture is frozen data) — that is exactly why the golden lives on the fixture, not on live fetches. Refreshing the fixture re-baselines deliberately.
**Relocation discretion calls (recommended):** one-off verification (ponytail default) — no standing CI guard; keep origin-derived URL (fork-friendly), document the `ogmo.dev` redirect already noted in `resolve_snapshot_url` docstring (verbatim: *"The derived URL may redirect to the canonical custom-domain URL"* [VERIFIED: scripts/refresh_test_fixtures.py:51-59]).

### Anti-Patterns to Avoid
- **Adding `live-tests` to `optimize.needs`:** couples the red check to publishing — exactly what D-01/D-08 forbid. `optimize` stays `needs: test`, `monitor-live` is the only new `needs` edge (on `live-tests`).
- **Step-level `continue-on-error` as the final design:** today's swallow makes failures green-only warnings (D-01's complaint). Step-level CoE is acceptable *inside* the job only as scaffolding before an explicit fail step (ci.yml pattern).
- **One issue per run:** violates D-02 single-issue lifecycle; `_open_issue()` list-by-label is the dedupe mechanism — reuse it.
- **Asserting live values in the scheduled job:** the existing suite is structural (`MAX_UNMATCHED = 2` tolerance, `tests/live/test_contract.py:18` verbatim [VERIFIED: tests/live/test_contract.py:18-22]; `test_select_yields_paid_tiers` skips cleanly with no AA data, lines 84-91). Phase 1 adds no new live assertions (CONTEXT: verify/harden, not author).
- **Hardcoding `ogmo.dev` or an owner in `refresh_test_fixtures.py`:** precedence `--url` → `$OGMO_SNAPSHOT_URL` → origin-derived (`resolve_snapshot_url`, lines 51-73); keep it.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Trimmed failure list | Custom log parser / junitxml plumbing | pytest `-rf` + `grep '^FAILED '` | Probe-verified one-line format; 12-test scale |
| Retry logic | `retry` action / composite action | 4-line bash loop in existing step | D-03 wants exactly one retry; an action adds supply-chain surface |
| Issue lifecycle | New script / `gh` REST code | Generalized `aa_failure_issue.py` (D-07) | Lifecycle already correct + tested; parameterization is small |
| Publish decoupling | New gate machinery | Job-level `continue-on-error` (D-08) + existing artifact gate | Docs-verified one-liner; artifact gate already enforces last-good |
| Baseline determinism | Live-fetch golden (flaky) | Fixture golden (Pattern 7) | Live catalogue drifts legitimately; fixture is frozen |

**Key insight:** Every mechanism this phase needs already exists in-repo or is a documented platform one-liner. The phase's risk is coupling (publish gate, pipefail, `needs` semantics), not missing features.

## Common Pitfalls

### Pitfall 1: `| tee` masks pytest's exit code
**What goes wrong:** `pytest … | tee out/live-tests.txt || status=$?` captures `tee`'s `0`; the job can never fail however red the tests are. **Why it happens:** pipeline exit = last command unless `pipefail`/`PIPESTATUS`. Locally verified: `$?` = 0, `PIPESTATUS[0]` = 1 [VERIFIED: this session]. Today's step has this shape (`run-optimizer.yml:88`) under step-level CoE, so it was invisible. **How to avoid:** `status=${PIPESTATUS[0]}` (Pattern 2) — correct with or without runner pipefail. **Warning signs:** green job with `FAILED` lines in the log; V0 smoke with injected failure stays green.

### Pitfall 2: Upload step never runs because the job already failed
**What goes wrong:** pytest step exits non-zero → subsequent steps skipped → no artifact (D-04 violated exactly when needed). **How to avoid:** Pattern 4 — upload with `if: always()` before the terminal fail, or single-block `run:` ending in `exit`. Mirror `monitor-aa`'s `always()` discipline. **Warning signs:** V0 smoke run has red job but empty artifacts list (`gh run download` finds nothing).

### Pitfall 3: `monitor-live` fires on push (skipped live job) or never fires
**What goes wrong:** `live-tests` has `if: schedule || workflow_dispatch` (`run-optimizer.yml:68` verbatim [VERIFIED: .github/workflows/run-optimizer.yml:67-71]); on push it's `skipped`. A monitor keyed naively on `needs.live-tests.result != 'success'` opens a spurious issue every push; keyed on `success()` it never runs after failure. **How to avoid:** monitor job `if:` mirrors `monitor-aa` + restricts to schedule/dispatch; script treats `skipped`/empty status as no-op. **Warning signs:** live issue created by a push run; or no issue after a genuinely red scheduled run.

### Pitfall 4: Job-level `continue-on-error` semantics for `needs.*.result` are undocumented
**What goes wrong:** `monitor-live` reads `needs.live-tests.result` expecting `failure`, but job-level CoE may report `success` (conclusion rewritten) — monitor closes/never opens the issue. **Why:** docs define outcome/conclusion only for steps [CITED: contexts page]; job `result` enum listed without CoE interaction [CITED: same]. **How to avoid:** V0 smoke records `result`, API `conclusion`, and UI state; monitor keys off the *observed* signal — safest cross-check: pass the pytest step's captured `status` output (`steps.<id>.outputs` / job output) rather than `needs.result`. Planner: prefer explicit job output `live_status` set by the run step (same `>> "$GITHUB_OUTPUT"` house pattern as `fetch` outputs, `run-optimizer.yml:226-235`). **Warning signs:** smoke shows job API conclusion `success` while step failed.

### Pitfall 5: Generalizing the monitor silently changes AA behaviour
**What goes wrong:** parameter refactor alters AA body/label/close conditions → `aa-failure` issue churn or missed recovery. **How to avoid:** D-07 guardrail — `tests/test_aa_failure_issue.py` (4 tests) must pass unmodified; AA mode defaults keep byte-identical body (tests assert `**Started failing**:` preservation, title/label membership — `tests/test_aa_failure_issue.py:31-88` [VERIFIED]). New live tests sit beside, not inside, those four. **Warning signs:** any edit needed in the existing test file beyond imports.

### Pitfall 6: Fixture refresh breaks the golden silently
**What goes wrong:** `refresh_test_fixtures.py` fetches from the *published* snapshot (live catalogue state); a refresh can change tiers legitimately, and an unmapped new model raises `KeyError` (verbatim: `f"no fictional rename for live model {real_id!r}; add it to RENAMES"` [VERIFIED: scripts/refresh_test_fixtures.py:125-131]). **How to avoid:** refresh is a deliberate reviewed commit updating golden in the same change; note the NATO rename addition. Origin today: `https://github.com/ogmodev/ogmo.git` [VERIFIED: this session] → derived `https://ogmodev.github.io/ogmo/snapshot.json` (redirects to `ogmo.dev`; Pages `html_url` probe-verified `https://ogmo.dev/ogmo/` via `gh api repos/ogmodev/ogmo/pages` [VERIFIED: this session]). **Warning signs:** golden test diffs only in tiers after a refresh with no catalogue-change explanation.

### Pitfall 7: Live suite red for environmental reasons reads as contract break
**What goes wrong:** key-less live run (`conftest.py:29-31` strips `AA_API_KEY` [VERIFIED: tests/live/conftest.py:26-31]) — AA-dependent test skips, but network blips fail fixtures (`live_snapshot` session fixture fetch). Retry (D-03) absorbs one blip; persistent upstream outage will (correctly) go red + open the issue — that is D-02 working, not a bug. **Avoid:** don't add `continue-on-error` back at step level to "fix" red; fix the contract or accept the issue. **Warning signs:** issue flapping open/close every 2h cycle → retry count or upstream issue, investigate outside phase scope.

## Code Examples

### Current live-tests step (verbatim, the edit surface)
```yaml
# Source: .github/workflows/run-optimizer.yml:67-97 [VERIFIED this session]
  live-tests:
    if: github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'
    name: Live Contract Tests
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v7
      - name: Set up environment
        uses: ./.github/actions/setup-env
      - name: Run live contract tests
        continue-on-error: true
        env:
          OCGO_LIVE: "1"
        run: |
          mkdir -p out
          status=0
          uv run pytest tests/live -m live 2>&1 | tee out/live-tests.txt || status=$?
          {
            echo "## Live contract tests"
            cat out/live-tests.txt
          } >> "$GITHUB_STEP_SUMMARY"
          if [[ "$status" -ne 0 ]]; then
            echo "::warning::Live contract tests failed; see Job Summary."
            echo "Live contract tests failed; see the output above." >> "$GITHUB_STEP_SUMMARY"
          fi
          exit "$status"
```

### Publish gate (verbatim — must stay untouched on primary path)
```yaml
# Source: .github/workflows/publish-pages.yml:42-44 [VERIFIED this session]
    if: >-
      github.event_name == 'workflow_dispatch' ||
      github.event.workflow_run.conclusion == 'success'
```

### AA monitor constants + lifecycle core (verbatim)
```python
# Source: scripts/aa_failure_issue.py:18-25,91-99 [VERIFIED this session]
LABEL = "aa-failure"
TITLE = "Artificial Analysis intelligence data is stale"
STARTED_MARKER = "**Started failing**:"
HEALTHY_SOURCES = {"aa_live", "aa_cache"}


def _gh(*args: str, body: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], input=body, capture_output=True, text=True, check=False)
```
Relevant verbatim healthy-close branch (lines 99-111): `if source in HEALTHY_SOURCES:` → comment `f"Artificial Analysis is healthy again (\`{source}\`). Closing this issue. "` + `issue close` [VERIFIED: scripts/aa_failure_issue.py:99-111].

### pytest `-rf` does the trimming (probe-verified this session)
```text
FAILED ../../../../../../tmp/opencode/probe/test_probe.py::test_fail_example
1 failed, 1 passed in 0.01s
```
Summary extraction: `grep '^FAILED ' out/live-tests.txt >> "$GITHUB_STEP_SUMMARY"` (plus the existing `## Live contract tests` heading). Note: with `-rf` the summary section header is `short test summary info`.

### Neutral-vs-failure precedent (verbatim, PR side — untouched)
```python
# Source: scripts/pareto_check.py:23 [VERIFIED this session]
verdict = "success" if a.status == "0" else "neutral" if a.status == "4" else "failure"
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Step-level `continue-on-error` on live-tests (visible-but-green) | Job-level `continue-on-error` (red job, green workflow) | This phase (D-08) | Failure becomes a check + issue, publishing unaffected |
| Full log dumped to step summary | Trimmed `-rf` list in summary, full log as artifact | This phase (D-04) | Scannable summary; evidence retained with retention-days |
| Separate monitor scripts (rejected) | One parameterized monitor | This phase (D-07) | One lifecycle implementation, two modes |

**Deprecated/outdated:** Dumping the entire pytest log into `$GITHUB_STEP_SUMMARY` (current `cat out/live-tests.txt` at `run-optimizer.yml:91` [VERIFIED]) — replaced by Pattern 3. No platform deprecations affect this phase.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Job-level `continue-on-error` leaves the job's check-run conclusion `failure` (red) while rescuing workflow conclusion | Summary D-08 box, Pattern 1 | D-08(a) violated literally; visibility falls back to issue+summary, or Pattern 6 fallback must be built (+1 plan). Mitigated by mandatory V0 smoke before monitor wiring is finalized |
| A2 | `needs.live-tests.result` after job-level CoE is `failure` | Pitfall 4 | Monitor keyed on it misfires; mitigation specified (explicit job output `live_status`) — planner should not rely on A2 |
| A3 | Hosted runner default bash lacks `pipefail` for this step | Pitfall 1 | If pipefail is on, today's capture works by accident; `PIPESTATUS` fix is correct either way — zero risk to recommendation |

**If this table is empty:** n/a — A1 needs the V0 smoke (user/planner confirmation via observation, not assumption).

## Open Questions

> **Resolution status:** all three questions below are resolved at planning time — Q2 and Q3 by the explicit planner choices recorded in plan 01-01, and Q1 resolved-with-V0-pending by the execution-scheduled V0 smoke (plan 01-01 Task 3) with both outcome branches planned (primary design confirmed, or the Pattern 6 fallback in plan 01-02 Task 1). Only the empirical V0 observation itself remains pending execution; no question is left open for a planner decision.

1. **D-08(a) empirical result** (RESOLVED)
   - What we know: (b) is docs-verified; step-level outcome/conclusion split is docs-verified; job-level red rendering is not stated in docs.
   - What's unclear: API `conclusion` + UI colour of a job-level-CoE failed job, and `needs.*.result` value.
   - Recommendation: V0 smoke task gates Patterns 5–6; record observed values in plan verification notes.
   - Resolution: (RESOLVED-WITH-V0-PENDING) the V0 smoke is scheduled as plan 01-01 Task 3, capturing the dispatched run id and recording job conclusion, workflow conclusion, publish trigger, and artifact presence; both branches are planned — primary one-line design if both legs pass, Pattern 6 fallback (plan 01-02 Task 1) if either leg fails.
2. **Live issue label colour/title exact strings** (RESOLVED)
   - What we know: label suggested `live-contract-failure` (discretion); AA uses colour `d73a4a` (`aa_failure_issue.py:113-121` verbatim `label create ... --color d73a4a` [VERIFIED: scripts/aa_failure_issue.py:113-121]).
   - Recommendation: planner picks (suggest a distinct colour, e.g. standard `fbca04` yellow for contract drift); no research needed.
   - Resolution: (RESOLVED) plan 01-01 Task 1 picks label `live-contract-failure`, title "Live contract tests are failing", label-create colour `fbca04`.
3. **Artifact retention days for live log** (RESOLVED)
   - What we know: `docs-site` uses `retention-days: 1` [VERIFIED: run-optimizer.yml:378]; D-04 only requires upload.
   - Recommendation: 7 days (planner discretion, one line).
   - Resolution: (RESOLVED) plan 01-01 Task 1 sets `retention-days: 7` on the `live-tests-log` artifact.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `uv` | all test commands | ✓ | 0.13.13 | — |
| Python | test suite | ✓ | 3.15.2 | — |
| `gh` CLI (authenticated) | monitor script, V0 smoke, REQ-009 API checks | ✓ | 2.106.1 | — |
| GitHub API (Actions jobs/pages) | V0 smoke assertions | ✓ | probed this session (runs + jobs + pages endpoints responded) | — |
| `actionlint` / `yamllint` | workflow YAML lint | ✗ (not on PATH) | — | `uv run python -c` YAML parse via… note: no yaml dep in stack; validate by `gh workflow view` after push + V0 dispatch. Non-blocking |
| Network (live sources + Pages snapshot) | live suite, fixture refresh | ✓ (Pages API + origin reachable this session) | — | `--input` local file for refresh |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** actionlint/yamllint — use successful `workflow_dispatch` smoke as the YAML validity proof.

## Validation Architecture

Nyquist enabled (no `.planning/config.json` → key absent ⇒ enabled). Test framework detected: pytest (`pyproject.toml:47-52`, markers `live`/`browser` [VERIFIED: pyproject.toml:47-52]); offline suite via `uv run pytest`; lint via `uv run ruff check` + `ruff format --check` (ci.yml).

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest >=9.0.0, ruff >=0.15.0 (dev group, `pyproject.toml:29-35`) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` |
| Quick run command | `uv run pytest tests/test_aa_failure_issue.py tests/test_baseline_golden.py -q` |
| Full suite command | `uv run pytest -q && uv run ruff check && uv run ruff format --check .` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| V0 (D-08 smoke, gates plan) | Job-level CoE: job red + workflow green + publish triggers | manual/API smoke (one-off) | `gh workflow run run-optimizer.yml` (scratch dispatch w/ injected failure) then `gh api repos/ogmodev/ogmo/actions/runs/<id>/jobs --jq '.jobs[]|select(.name=="Live Contract Tests")|.conclusion'` expect `failure`; `gh run view <id> --json conclusion` expect `success` | ❌ Wave 0 — planner creates smoke steps in plan; not a committed test |
| REQ-001 / SC1 | Scheduled job runs exact command; failures in summary; ruff+pytest exit 0 | offline unit + workflow observation | `uv run pytest -q; uv run ruff check` exit 0; `grep -n 'OCGO_LIVE' .github/workflows/run-optimizer.yml` and `-m live` present; summary contains `^FAILED ` lines on a failing dispatch | ✅ existing suite; ❌ Wave 0: live-mode monitor tests |
| REQ-001 / SC2 | Exit `4` neutral (PR Pareto check), exit `1` real failure; last-good `select.json` preserved | existing offline tests + gate inspection | `uv run pytest tests/test_aa_failure_issue.py -q` (4 passed baseline); inspect `optimizer_status` gate (`run-optimizer.yml:373`) + publish gate unchanged; PR path untouched (`pareto_check.py:23`) | ✅ exists |
| REQ-001 / D-03 | One retry: first-attempt transient failure does not fail job | workflow smoke (inject fail-then-pass) | V0-style dispatch with flaky injection: attempt-1 fail, attempt-2 pass ⇒ job `success`, no issue | ❌ Wave 0 (smoke only, not committed) |
| REQ-001 / D-04 | Artifact uploaded on failure; issue lists failures + run link | monitor unit tests (fake `gh`) | `uv run pytest tests/test_issue_monitor.py -q` — assert create/edit body contains run URL + `FAILED` nodeids; close-on-recovery comments+closes | ❌ Wave 0 — new test file (or extended existing) |
| REQ-009 / SC3 | Zero `dbensmith`; canonical URLs; Pages from new origin; origin-derived refresh works; package names unchanged | one-off verification commands (in phase PR description) | `git grep -n dbensmith -- README.md docs/ scripts/` expect zero hits (exit 1 from grep); `git grep -n 'ogmo.dev/ogmo' -- README.md docs/how-to/consume-published-json.md` hits present; `gh api repos/ogmodev/ogmo/pages --jq .html_url` = `https://ogmo.dev/ogmo/`; `uv run python scripts/refresh_test_fixtures.py --help` + dry resolve: `uv run python -c "from scripts.refresh_test_fixtures import resolve_snapshot_url; print(resolve_snapshot_url())"` → `https://ogmodev.github.io/ogmo/snapshot.json`; `grep -n 'name = ' pyproject.toml` unchanged | ✅ commands verified this session |
| SC4 | `schema_version: 1`; fixture paid tiers unchanged; zero new runtime deps | new offline golden test | `uv run pytest tests/test_baseline_golden.py -q` — asserts Pattern 7 values; `uv run python -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies'])"` = exactly httpx+pydantic | ❌ Wave 0 — new test file |

### Sampling Rate
- **Per task commit:** quick run command above
- **Per wave merge:** full suite command
- **Phase gate:** full suite green + V0 smoke recorded + REQ-009 command outputs recorded, before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `tests/test_baseline_golden.py` — covers SC4 (fixture golden + key-set + schema_version lock)
- [ ] Live-mode monitor tests (`tests/test_issue_monitor.py` new, or extended `tests/test_aa_failure_issue.py` without altering the 4 existing tests) — covers D-02/D-07
- [ ] V0 D-08 smoke procedure written into the plan's verification steps (job conclusion, workflow conclusion, publish trigger, artifact presence, retry behaviour) — covers D-01/D-03/D-04/D-08

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | unchanged; no new credentials (monitor uses existing `GH_TOKEN` with `issues: write`, `run-optimizer.yml:398-399` verbatim under `permissions:` [VERIFIED: .github/workflows/run-optimizer.yml:397-399]) |
| V3 Session Management | no | — |
| V4 Access Control | yes (least privilege) | `live-tests` keeps `contents: read` only (`run-optimizer.yml:72-73` verbatim [VERIFIED]); only `monitor-live` gains `issues: write` (mirror `monitor-aa`). Publish workflow perms untouched |
| V5 Input Validation | yes | Monitor script: failure text (test nodeids/assertion lines) flows into issue body via stdin (`--body-file -`, existing pattern lines 125-127) — never interpolated into shell; keep that. Test-failure text is upstream-controlled data: cap length (e.g. trimmed list already small) |
| V6 Cryptography | no | — |

### Known Threat Patterns for GitHub Actions + `gh` scripts

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Script injection via env/event data into `run:` shell | Tampering | Pass data via `env:` (existing house pattern, e.g. `RUN_URL` env at `run-optimizer.yml:409`), never `${{ }}` inline in shell |
| Over-privileged job token leaking to live-test code | Information disclosure | `live-tests` job has no secrets (key-less by design, `conftest.py:30` strips AA key); monitor job separate with only `issues: write` |
| Artifact containing secrets | Information disclosure | `out/live-tests.txt` is pytest output only (no env dumps); never `env/printenv` into the log. Note Pages-published `fetch-log.txt` precedent — keep live log artifact-private (job artifact, not `out/site/`) |

## Sources

### Primary (HIGH confidence)
- Repo files read verbatim this session: `.github/workflows/{run-optimizer,publish-pages,pr-ci,ci}.yml`, `scripts/{aa_failure_issue,refresh_test_fixtures,pareto_check}.py`, `tests/{test_aa_failure_issue,live/test_contract,live/conftest}.py`, `pyproject.toml`, `.planning/{REQUIREMENTS,ROADMAP,PROJECT,STATE}.md`, `01-CONTEXT.md`, `research/SUMMARY.md`
- GitHub API probes this session: recent `run-optimizer` runs (5× `success`), latest run jobs, `repos/ogmodev/ogmo/pages` (`html_url: https://ogmo.dev/ogmo/`, `build_type: workflow`)
- Local probes this session: `git grep dbensmith` (zero hits over `README.md docs/ scripts/`), `ogmo.dev` hits in README/docs, fixture golden tiers + key set, `-rf` FAILED-line format, bash PIPESTATUS semantics, `tests/test_aa_failure_issue.py` 4 passed, live suite collects 12 `-m live` tests

### Secondary (MEDIUM confidence)
- GitHub workflow-syntax docs — `jobs.<job_id>.continue-on-error` semantics + step outcome/conclusion + `needs.result` enum [CITED: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idcontinue-on-error , https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#needs-context , https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run]

### Tertiary (LOW confidence)
- None relied upon. Job-level red rendering (A1) is explicitly left to the V0 empirical smoke, not to web anecdote.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - zero-new-deps verified by direct `pyproject.toml` read + tomllib probe; actions already in use
- Architecture: HIGH for publish gates/monitor/retry/artifact shapes (all read verbatim); MEDIUM for D-08(a) pending V0 smoke
- Pitfalls: HIGH - P1 probe-verified locally; P2–P7 grounded in read-verbatim workflow/script lines

**Research date:** 2026-12-17
**Valid until:** 2026-12-31 (repo-state facts; re-verify greps/pages at plan execution — cheap commands specified)
