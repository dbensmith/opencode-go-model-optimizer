---
phase: 01-baseline-live-contracts-repo-relocation
reviewed: 2026-12-17T17:30:51Z
depth: standard
files_reviewed: 4
files_reviewed_list:
  - .github/workflows/run-optimizer.yml
  - scripts/aa_failure_issue.py
  - tests/test_baseline_golden.py
  - tests/test_issue_monitor.py
findings:
  critical: 0
  warning: 9
  info: 2
  total: 11
  necessity: 0
status: issues_found
---

# Phase 1: Code Review Report

**Reviewed:** 2026-12-17T17:30:51Z
**Depth:** standard
**Files Reviewed:** 4
**Status:** issues_found

## Summary

Reviewed the hardened `live-tests` job, the new `monitor-live` job, the
generalized issue monitor, and the two new test files at standard depth,
cross-checking call sites in `tests/test_aa_failure_issue.py`,
`tests/live/conftest.py`, and the `publish-pages.yml` success gate for
context. The scoped tests pass (15 passed), but they do not cover the
failure paths below.

Security surfaces checked clean: no hardcoded secrets, the live and
monitor jobs keep `contents: read` (monitor adds only `issues: write`),
secrets/tokens and inter-job signals pass via `env:` only (no `${{ }}`
interpolation into `run:` scripts), and issue create/edit bodies go to
`gh` over stdin (`--body-file -`), so failure text cannot become a
command argument. Job timeouts and the workflow concurrency group are
present. Necessity was assessed per the standard-depth rubric: no
finding is provable as guarding an impossible state, so `necessity: 0`.

The defects are concentrated in signal fidelity: the tracked issue can
carry an empty started-failing timestamp forever, the retry logic
pollutes the failure list it reports, several failure classes never
reach the monitor at all, and `gh` failures are completely silent.

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: "**Started failing**" timestamp is empty on creation and stays empty forever

**File:** `scripts/aa_failure_issue.py:142-143`
**Issue:** On the create path both modes pass `started=""` (`else ""` at
lines 142 and 194-195) instead of generating a timestamp, so a new issue
body contains `**Started failing**: ` with no value. On every later run
`_started_failing` (lines 68-73) finds that marker line and returns
`line[len(STARTED_MARKER):].strip()`, i.e. `""` — the empty-line branch
never falls through to the `datetime.now(UTC)` default, so the empty
value is preserved forever. Reproduced locally: `_live_issue_body(...,
started="")` round-trips through `_started_failing` to `""`. The new
tests mask this: `test_live_failure_opens_an_issue` never asserts the
timestamp, and `test_live_failure_with_empty_failures_still_opens`
(test_issue_monitor.py:130) asserts only the marker prefix.
**Fix:**
```python
def _started_failing(body: str) -> str:
    for line in body.splitlines():
        if line.startswith(STARTED_MARKER):
            return line[len(STARTED_MARKER) :].strip() or datetime.now(UTC).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
```
and pass a generated timestamp (not `""`) on the create path at lines
142/194. Add a test asserting a non-empty ISO timestamp on create and
its preservation on the next update. This changes the AA body only by
filling the previously blank field, which the AA guardrail tests do not
lock.

### WR-02: Retry appends to the log, so the reported FAILED list includes first-attempt failures

**File:** `.github/workflows/run-optimizer.yml:105`
**Issue:** The retry uses `tee -a out/live-tests.txt` (line 105), and
both the step summary (line 115) and the `live_failures` output (line
124) grep the whole combined file. Consequences: (a) when the retry
passes, the summary still lists attempt-1 `FAILED` lines under
`## Live contract tests` on a green job (and `live_failures` is
non-empty despite `live_status=success`); (b) when the retry fails with
a different set of failures, the issue lists the union of both
attempts, including tests that passed on the retry — dead-ends for
whoever triages the tracked issue. The artifact containing both
attempts is desirable; the extracted failure list must describe only
the final attempt.
**Fix:**
```bash
attempt_log=out/live-tests.txt
uv run pytest tests/live -m live -rf 2>&1 | tee "$attempt_log"
status=${PIPESTATUS[0]}
if [[ "$status" -ne 0 ]]; then
  attempt_log=out/live-tests-retry.txt
  uv run pytest tests/live -m live -rf 2>&1 | tee "$attempt_log"
  status=${PIPESTATUS[0]}
  cat "$attempt_log" >> out/live-tests.txt
fi
# summary and outputs grep "$attempt_log", not the combined artifact
```

### WR-03: Empty LIVE_STATUS (job failed before writing outputs) is a silent no-op in the monitor

**File:** `.github/workflows/run-optimizer.yml:483-484`
**Issue:** `monitor-live` receives only `needs.live-tests.outputs.*`.
If the job dies before the live step writes outputs — checkout or
`setup-env` failure (lines 80-83), or the 10-minute job timeout firing
mid-pytest (line 72; note the timeout was not raised even though the
retry now runs the suite twice, lines 101-106) — both outputs are
empty, so `LIVE_STATUS=""`. In `_main_live` (scripts/aa_failure_issue.py:130-131)
any status other than `success`/`failure` returns 0: no issue is opened
for a persistently red live job, and an existing open issue is neither
updated nor closed. "Job never produced a status" is indistinguishable
from "job legitimately skipped", even though the monitor's `if`
(lines 462-465) already restricts it to schedule/dispatch on main,
where the live job always runs.
**Fix:** Pass the job result explicitly and treat failed-before-output
as failure, keeping explicit `skipped` a no-op; also raise the
`live-tests` timeout to cover two attempts:
```yaml
LIVE_JOB_RESULT: ${{ needs.live-tests.result }}
```
```python
live_status = os.environ.get("LIVE_STATUS") or ""
if not live_status and os.environ.get("LIVE_JOB_RESULT") in {"failure", "cancelled"}:
    live_status = "failure"
    failures = failures or "(live-tests job failed before reporting; see the run log)"
```

### WR-04: Unknown MONITOR_MODE silently falls through to AA mode and can open a spurious AA issue

**File:** `scripts/aa_failure_issue.py:162-164`
**Issue:** Dispatch is `(os.environ.get("MONITOR_MODE") or "aa").lower()
== "live"`; every other value — typo, trailing space (`"live "` is not
stripped), future mode name — falls into the AA branch, where
`BENCHMARK_SOURCE` defaults to `"none"` (line 164), an unhealthy
source. Reproduced locally: `MONITOR_MODE=liv` with no benchmark env
created an `aa-failure` issue ("no AA data on the site") instead of
doing nothing. The current workflow sets exact values, so this is
latent, but the generalized script is now env-driven from two jobs and
a one-character config typo manufactures a false AA outage issue (and
would comment/close the real AA issue if a healthy `BENCHMARK_SOURCE`
ever leaked in).
**Fix:**
```python
mode = (os.environ.get("MONITOR_MODE") or "aa").strip().lower()
if mode == "live":
    return _main_live()
if mode != "aa":
    print(f"aa_failure_issue: unknown MONITOR_MODE {mode!r}; no-op", file=sys.stderr)
    return 0
```
Add tests for explicit `aa`, `LIVE`, `" live "`, and an unknown mode.
Apply the same strip/lower normalization to `LIVE_STATUS` comparisons
at lines 116/130 while there — `"Failure"` currently no-ops as well.

### WR-05: All gh failures are silent, and a failed issue-list is treated as "no issue" (duplicate-create risk)

**File:** `scripts/aa_failure_issue.py:27-28`
**Issue:** `_gh` runs with `capture_output=True` and no timeout, and
every call site except `_open_issue` discards the result, including
stderr — so auth failures, missing labels, and API errors produce a
green job, exit 0, and no log line anywhere. Worse, `_open_issue`
(lines 59-65) returns `None` indiscriminately for non-zero exit,
unparseable JSON, and a genuinely empty list. On the failure path the
callers treat `None` as "no issue exists" and issue `issue create`,
so a transient `gh issue list` failure while an issue is already open
creates a duplicate; with `--limit 1` (line 54-55) the older duplicate
is then never selected again and stays open forever. Reproduced
locally: with every `gh` call returning rc=1, `main()` still returned
0 after attempting label+issue creation. A missing `gh` binary raises
uncaught `FileNotFoundError` before any status handling.
**Fix:**
```python
def _gh(*args: str, body: str | None = None) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            ["gh", *args], input=body, capture_output=True, text=True, check=False, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"aa_failure_issue: gh invocation failed: {exc}", file=sys.stderr)
        return subprocess.CompletedProcess(args, 127, "", str(exc))
    if result.returncode != 0 and result.stderr:
        print(
            f"aa_failure_issue: gh {args[0]} {args[1]} rc={result.returncode}: {result.stderr.strip()}",
            file=sys.stderr,
        )
    return result
```
Distinguish list-error from no-issue (sentinel or exception caught in
`main`/`_main_live`) and abort the create on list error. The test fake
(test_issue_monitor.py:12-25) needs a `stderr` attribute to match.

### WR-06: Trimmed failure extraction misses ERROR lines (session-fixture failures report nothing)

**File:** `.github/workflows/run-optimizer.yml:101`
**Issue:** The step runs `pytest ... -rf` and extracts
`grep '^FAILED '` (lines 115, 124). But the live suite's session
fixtures fetch the network (`tests/live/conftest.py:19-31`:
`fetch_docs_mdx`, `fetch_and_build_snapshot`); when those raise, every
affected test is reported as `ERROR ...` in the short summary, not
`FAILED`, and `-rf` does not even emit those lines. A persistent
upstream fetch outage — the most likely live failure — therefore
produces a step summary with only the `## Live contract tests` header
and an issue body falling back to "(no FAILED lines recorded; see the
run log)", defeating the D-04 trimmed-list requirement.
**Fix:** Run with `-rfE` and extract `grep -E '^(FAILED|ERROR) '`
in both the summary block (line 115) and the output block (line 124).

### WR-07: monitor-live has no job-level continue-on-error, so a monitor checkout/timeout failure fails the workflow and blocks publishing

**File:** `.github/workflows/run-optimizer.yml:460-485`
**Issue:** The monitor step has step-level `continue-on-error: true`
(line 477), but the job itself does not: a failed `actions/checkout`
(lines 473-474, unprotected) or a job timeout (line 468; `_gh` has no
timeout, WR-05) fails `monitor-live`, which fails the whole workflow
conclusion — and `publish-pages.yml` (lines 42-44) deploys only on
`workflow_run.conclusion == 'success'`, so that cycle's good
`optimize` output is not published. This contradicts the script's own
contract ("the optimizer run must stay green regardless of this
script", scripts/aa_failure_issue.py:8) and reintroduces, via the
monitor, exactly the publish coupling D-08 removed for the live job.
The same latent flaw exists in `monitor-aa` (lines 432-458).
**Fix:** Add job-level `continue-on-error: true` to `monitor-live`
(and `monitor-aa` for consistency):
```yaml
  monitor-live:
    needs: live-tests
    continue-on-error: true
    ...
```

### WR-08: Baseline golden locks a hand-copied flag set and only primary-plan tier values

**File:** `tests/test_baseline_golden.py:18-27`
**Issue:** The docstring (lines 3-5) claims the golden runs select
"with the publish flags from `.github/workflows/run-optimizer.yml`",
but `PUBLISH_FLAGS` is a manually duplicated copy; nothing in the test
reads the workflow. If the workflow's select invocation
(run-optimizer.yml:317-319) changes `--top-n`, `--explain`, or a
privacy flag, the golden keeps testing the old flags and stays green —
it locks a copy, not the published shape. Coverage is also narrower
than the "key-set lock" name promises: only the `go` plan's tier
values are asserted (lines 39-42); `go-plus`/`go-teams` payloads are
checked only for plan name and tier key names (lines 44-46), and
nested shapes under `profiles`/`settings`/`explanations` are unlocked
(lines 51-66 checks top-level keys only), so a per-plan or nested
shape regression passes silently.
**Fix:** Assert the workflow still invokes select with exactly these
flags (e.g. assert the literal select command lines from
run-optimizer.yml:317-319 appear in the workflow text — no new YAML
dependency needed), and assert explicit tier values (and payload key
sets) for every plan, not just `go`.

### WR-09: Issue-monitor test fake ignores the --label argument, so a wrong-label regression is undetectable

**File:** `tests/test_issue_monitor.py:18-28`
**Issue:** `_record`'s fake `_gh` answers any `("issue", "list")` call
with the same canned issue, regardless of the `--label` value that
`_open_issue` passes (scripts/aa_failure_issue.py:47-58). Label
parameterization is the core of the D-07 generalization, yet if
`_main_live` regressed to querying the AA label (line 114), the live
update/close tests would still pass — the fake would hand back the
"live" issue anyway, and the code would edit/close the wrong issue in
production. The fake also always returns rc=0 with no `stderr`, so the
WR-05 error paths (list failure, malformed JSON) have no coverage.
**Fix:** Make the fake parse the `--label` argument and return the
canned issue only when it matches the label under test; assert the
list call's label in each mode; add rc!=0 and malformed-JSON list
cases asserting no `issue create` is attempted.

## Info

### IN-01: test_live_single_failure_lists_exactly_that_line duplicates test_live_failure_opens_an_issue

**File:** `tests/test_issue_monitor.py:107-117`
**Issue:** This test repeats the setup and assertions of
`test_live_failure_opens_an_issue` (lines 31-44) verbatim, adding only
a `count(...) == 1` check on the same single FAILED line. Two tests
maintaining the same scenario double the upkeep and invite drift.
**Fix:** Fold the count assertion into `test_live_failure_opens_an_issue`
and delete the duplicate (or parametrize the shared scenario).

### IN-02: Failure lines are inserted raw into the public issue markdown

**File:** `scripts/aa_failure_issue.py:94-102`
**Issue:** `failures` is interpolated unescaped into the issue body
(line 101), outside any code fence. `FAILED` lines carry pytest's
short assertion text, and live-test assertions embed live catalogue
data (e.g. model-id lists in `tests/live/test_contract.py`), so
upstream-controlled strings land in a public GitHub issue where
markdown links/headings or `@mentions` in that text would render or
notify. The stdin body-file transport prevents shell/argument
injection; this is only about content rendering. There is also no
length cap if many tests fail.
**Fix:** Wrap the failures in a fenced block and truncate:
```python
("```text",)
(failures[:4000] or "(no FAILED/ERROR lines recorded; see the run log)",)
("```",)
```
(update the fallback wording if WR-06 lands).

---

_Reviewed: 2026-12-17T17:30:51Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
