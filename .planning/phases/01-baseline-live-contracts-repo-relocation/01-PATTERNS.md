# Phase 01: Baseline — Live Contracts & Repo Relocation - Pattern Map

**Mapped:** 2026-12-17
**Files analyzed:** 8 (4 primary create/modify + 1 guardrail + 2 conditional + 1 conditional pair counted as script+fixture)
**Analogs found:** 8 / 8

> All analog paths below were verified git-tracked this session (`git ls-files -- <path>` non-empty). No gitignored mirrors are named. Line numbers are from direct reads this session, not RESEARCH quotes alone.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `.github/workflows/run-optimizer.yml` (MODIFY: `live-tests` hardening D-01/D-03/D-04/D-08 + NEW `monitor-live` job D-02/D-07) | config (workflow) | event-driven (schedule/dispatch) + batch | itself: `live-tests` job (lines 67–97) + `monitor-aa` job (lines 388–414) + `optimize` artifact/fail gates (lines 372–386) in same file; `.github/workflows/ci.yml` collect-then-fail pattern | exact (self + cross-workflow) |
| `scripts/aa_failure_issue.py` (MODIFY: generalize to parameterized monitor D-07, keep path) | utility (script/service) | event-driven: env-in → GitHub-issue CRUD (`gh`), best-effort | itself (lines 1–132) | exact (self) |
| `tests/test_issue_monitor.py` (NEW live-mode tests; alternative: extend existing file without altering its 4 tests) | test | transform: fake-`gh` env-in → assert calls/body | `tests/test_aa_failure_issue.py` `_record` harness (lines 18–28) | exact |
| `tests/test_baseline_golden.py` (NEW golden SC4/Pattern 7) | test | transform: fixture snapshot → `select` JSON → assert tiers/`schema_version`/key-set | `tests/test_cli.py` `test_cli_select_json` (169–182) + `test_cli_select_all_plans_json_by_default` (261–276); `tests/conftest.py` `snap_path` (176–192) | exact |
| `.github/workflows/publish-pages.yml` (CONDITIONAL MODIFY — D-08 fallback Pattern 6 ONLY if V0 smoke fails; otherwise untouched) | config (workflow) | event-driven (`workflow_run` completed) | itself: conclusion gate (42–44) + artifact-exists gate (76–84) | exact (self, fallback only) |
| `tests/test_aa_failure_issue.py` (GUARDRAIL: 4 tests pass unchanged-in-behaviour; extend only beside, not inside, per Pitfall P5) | test | transform: fake-`gh` env-in → assert calls | itself (lines 1–88) | exact (self) |
| `scripts/refresh_test_fixtures.py` (CONDITIONAL: verification-only on primary path; edit only on deliberate fixture refresh) | utility (script) | file-I/O transform: published snapshot → NATO-renamed fixture | itself: `resolve_snapshot_url` (51–73) + `RENAMES` (77–115) | exact (self) |
| `tests/fixtures/live_snapshot.json` (CONDITIONAL: refresh only as deliberate reviewed commit with golden update) | model/data (fixture) | file-I/O: frozen snapshot consumed by offline tests | itself (`schema_version: 4`, line 2); produced by `scripts/refresh_test_fixtures.py:125–151` | exact (self) |

Not committed files (see §No Analog Found): V0 D-08 smoke procedure, REQ-009 one-off verification commands — planner puts both in plan verification/PR description, not new files.

## Pattern Assignments

### `.github/workflows/run-optimizer.yml` — `live-tests` hardening + new `monitor-live` job (config/workflow, event-driven)

**Analog:** itself (live-tests 67–97, monitor-aa 388–414, optimize gates 372–386) + `.github/workflows/ci.yml` (collect-then-fail)

**Current `live-tests` job — the edit surface (lines 67–97). Note line 82 step-level CoE to MOVE to job level, and line 88 `|| status=$?` BUG to fix (Pitfall P1), not copy:**
```yaml
# .github/workflows/run-optimizer.yml:67-97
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
        continue-on-error: true   # <- DELETE from step; add at JOB level (D-08)
        env:
          OCGO_LIVE: "1"
        run: |
          mkdir -p out
          status=0
          uv run pytest tests/live -m live 2>&1 | tee out/live-tests.txt || status=$?
          {
            echo "## Live contract tests"
            cat out/live-tests.txt    # <- REPLACE full dump with trimmed -rf list (D-04)
          } >> "$GITHUB_STEP_SUMMARY"
          if [[ "$status" -ne 0 ]]; then
            echo "::warning::Live contract tests failed; see Job Summary."
            echo "Live contract tests failed; see the output above." >> "$GITHUB_STEP_SUMMARY"
          fi
          exit "$status"
```

**D-08 invariant — `optimize` decoupling (lines 99–101), do NOT add `live-tests` to `needs`:**
```yaml
# .github/workflows/run-optimizer.yml:99-101
  optimize:
    needs: test
    name: Run Optimizer & Publish Site
```

**Collect-then-fail scaffolding inside the job — copy from `ci.yml` (steps collect with `continue-on-error`, `always()` summary, explicit terminal fail step). This is how step-level CoE may remain *inside* the job without swallowing the failure (RESEARCH Pattern 4):**
```yaml
# .github/workflows/ci.yml:26-31, 40-45 (pipefail + tee per check)
      - name: Check code formatting
        id: format
        continue-on-error: true
        run: |
          set -o pipefail
          uv run ruff format --check 2>&1 | tee out/ci/format.txt
```
```yaml
# .github/workflows/ci.yml:110-114 (terminal fail gate — mirror shape after artifact upload)
      - name: Fail if any CI check failed
        if: steps.format.outcome != 'success' || steps.lint.outcome != 'success' || steps.pytest.outcome != 'success' || steps.build.outcome != 'success'
        run: |
          echo "::error::One or more CI checks failed."
          exit 1
```

**Pitfall P1 fix shape (RESEARCH Pattern 2; `PIPESTATUS[0]` is correct with or without runner `pipefail`, unlike line 88 above and unlike copying `ci.yml:30` alone):** add `-rf` (Pattern 3), capture `status=${PIPESTATUS[0]}`, retry once with `tee -a out/live-tests.txt`, exit with second attempt's status LAST — after summary + artifact steps, or keep pytest step CoE-in-job + terminal fail step per ci.yml above. Invariant planner must preserve: artifact exists on failure runs (Pitfall P2).

**Artifact upload gate — copy shape from `optimize` (this is the `if: always()` discipline that prevents Pitfall P2):**
```yaml
# .github/workflows/run-optimizer.yml:372-378
      - name: Upload Docsify site artifact
        if: always() && steps.optimizer.outputs.optimizer_status == '0' && hashFiles('out/site/_home.md') != ''
        uses: actions/upload-artifact@v7
        with:
          name: docs-site
          path: out/site
          retention-days: 1
```
For live log: `if: always() && hashFiles('out/live-tests.txt') != ''`, `name: live-tests-log`, `path: out/live-tests.txt` (retention planner-discretion, RESEARCH suggests 7). Mirror the terminal fail step from same file (lines 380–386: `Fail if the optimizer failed` with `steps.optimizer.outputs.optimizer_status != '0'` → `exit 1`).

**Explicit job output for the monitor — copy `GITHUB_OUTPUT` heredoc pattern (Pitfall P4: do NOT rely on undocumented `needs.live-tests.result` after job-level CoE; pass captured `live_status`):**
```bash
# .github/workflows/run-optimizer.yml:226-235 (fetch step outputs)
          {
            echo "benchmark_source=$bench_src"
            echo "benchmark_error<<EOF"
            echo "$bench_err"
            echo "EOF"
            echo "benchmark_error_transient=$bench_transient"
            echo "intelligence_fetched_at=$intel_at"
            echo "aa_cache_exists=$aa_cache_exists"
            echo "ratelimit_updated=$ratelimit_updated"
          } >> "$GITHUB_OUTPUT"
```
The `key<<EOF … EOF` heredoc is also the multiline-safe shape for passing the trimmed `FAILED` list to `monitor-live` (RESEARCH Pattern 5, `LIVE_FAILURES`).

**New `monitor-live` job — clone `monitor-aa` exactly, changing `needs`/trigger/env (lines 388–414):**
```yaml
# .github/workflows/run-optimizer.yml:388-414
  monitor-aa:
    needs: optimize
    if: >-
      always() && github.ref == 'refs/heads/main' &&
      (github.event_name == 'push' || github.event_name == 'schedule' ||
       github.event_name == 'workflow_dispatch')
    name: Monitor Artificial Analysis failures
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: read
      issues: write
    steps:
      - uses: actions/checkout@v7
      - name: Open, update or close the AA-failure issue
        continue-on-error: true
        env:
          GH_TOKEN: ${{ github.token }}
          GH_REPO: ${{ github.repository }}
          RUN_URL: ${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}
          BENCHMARK_SOURCE: ${{ needs.optimize.outputs.benchmark_source }}
          BENCHMARK_ERROR: ${{ needs.optimize.outputs.benchmark_error }}
          BENCHMARK_ERROR_TRANSIENT: ${{ needs.optimize.outputs.benchmark_error_transient }}
          INTELLIGENCE_FETCHED_AT: ${{ needs.optimize.outputs.intelligence_fetched_at }}
        run: python3 scripts/aa_failure_issue.py
```
Planner deltas for `monitor-live`: `needs: live-tests`; `if:` = `always() && github.ref == 'refs/heads/main' && (schedule || workflow_dispatch)` (EXCLUDE push — live-tests is skipped on push, Pitfall P3; script also no-ops on skipped/empty status); env `MONITOR_MODE=live` + `LIVE_FAILURES` + `RUN_URL` (same name/expression as line 409) + live status output from the job-output pattern above; keep `permissions: contents: read + issues: write`, `timeout-minutes: 5`, step `continue-on-error: true`, and `python3 scripts/aa_failure_issue.py` invocation shape. AA path invocation stays byte-identical (default mode, line 414).

**Trimmed summary (D-04):** keep heading at line 90 (`echo "## Live contract tests"`), replace `cat out/live-tests.txt` (line 91, deprecated full dump) with `grep '^FAILED ' out/live-tests.txt` from the `-rf` run.

---

### `scripts/aa_failure_issue.py` (utility, event-driven env → issue CRUD)

**Analog:** itself — generalize constants/`main()` behind env mode; lifecycle helpers unchanged.

**Imports + constants — parameterize per mode, keep AA defaults byte-identical (lines 10–25):**
```python
# scripts/aa_failure_issue.py:10-25
from __future__ import annotations
import json
import os
import subprocess
import sys
from datetime import UTC, datetime

LABEL = "aa-failure"
TITLE = "Artificial Analysis intelligence data is stale"
STARTED_MARKER = "**Started failing**:"
HEALTHY_SOURCES = {"aa_live", "aa_cache"}


def _gh(*args: str, body: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], input=body, capture_output=True, text=True, check=False)
```
Live mode adds its own triple beside these (RESEARCH Pattern 5): label `live-contract-failure`, title e.g. `"Live contract tests are failing"`, healthy iff live status == `success` (prefer explicit job output over `needs.*.result`, Pitfall P4). Keep `_gh` signature verbatim — tests monkeypatch it.

**Single-issue dedupe + started-timestamp preservation — reuse unchanged, parameterize `LABEL` only (lines 42–70):**
```python
# scripts/aa_failure_issue.py:42-70
def _open_issue() -> dict[str, object] | None:
    """Return the open issue carrying the dedicated label, if any."""
    result = _gh(
        "issue",
        "list",
        "--state",
        "open",
        "--label",
        LABEL,
        "--limit",
        "1",
        "--json",
        "number,body,url",
    )
    if result.returncode != 0:
        return None
    try:
        issues = json.loads(result.stdout or "[]")
    except ValueError:
        return None
    return issues[0] if issues else None


def _started_failing(body: str) -> str:
    """Keep the original failure timestamp when updating an existing issue."""
    for line in body.splitlines():
        if line.startswith(STARTED_MARKER):
            return line[len(STARTED_MARKER) :].strip()
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
```

**Body builder — AA body bytes must stay identical (guarded by existing tests); live body is a parallel per-mode template feeding `LIVE_FAILURES` + `RUN_URL` (lines 73–88):**
```python
# scripts/aa_failure_issue.py:73-88
def _issue_body(error: str, fetched_at: str, run_url: str, started: str, transient: bool) -> str:
    age = f"{_age(fetched_at)} old ({fetched_at})" if fetched_at else "no AA data on the site"
    return "\n".join(
        [
            "The latest optimizer run could not refresh Artificial Analysis benchmarks.",
            "OpenCode picks are still published, but the intelligence rankings behind them are stale.",
            "",
            f"{STARTED_MARKER} {started}",
            f"**Failure reason**: {error or 'no reason recorded'}",
            f"**Classification**: {'transient' if transient else 'real failure'}",
            f"**Data being served**: {age}",
            f"**Latest run**: {run_url or 'unknown'}",
            "",
            "This issue is updated automatically by `run-optimizer.yml` and closes when AA recovers.",
        ]
    )
```

**Lifecycle core — healthy-close + label-create + edit/create; best-effort `return 0` always (docstring lines 6–7: "the optimizer run must stay green regardless of this script"). Generalize the predicate/strings, keep flow (lines 91–128):**
```python
# scripts/aa_failure_issue.py:91-128
def main() -> int:
    source = os.environ.get("BENCHMARK_SOURCE") or "none"
    error = os.environ.get("BENCHMARK_ERROR") or ""
    fetched_at = os.environ.get("INTELLIGENCE_FETCHED_AT") or ""
    run_url = os.environ.get("RUN_URL") or ""
    transient = os.environ.get("BENCHMARK_ERROR_TRANSIENT", "").lower() == "true"
    issue = _open_issue()
    if source in HEALTHY_SOURCES:
        if issue is not None:
            number = issue["number"]
            _gh(
                "issue",
                "comment",
                str(number),
                "--body",
                f"Artificial Analysis is healthy again (`{source}`). Closing this issue. "
                f"Latest run: {run_url or 'unknown'}",
            )
            _gh("issue", "close", str(number))
        return 0
    _gh(
        "label",
        "create",
        LABEL,
        "--color",
        "d73a4a",
        "--description",
        "Artificial Analysis intelligence data is stale or unavailable",
    )
    started = _started_failing(str(issue.get("body") or "")) if issue is not None else ""
    body = _issue_body(error, fetched_at, run_url, started, transient)
    if issue is not None:
        _gh("issue", "edit", str(issue["number"]), "--body-file", "-", body=body)
    else:
        _gh("issue", "create", "--title", TITLE, "--label", LABEL, "--body-file", "-", body=body)
    return 0
```
Security note carried from source: body goes via stdin `--body-file -` (lines 125–127), never shell-interpolated — keep for live failure text (upstream-controlled data).

---

### `tests/test_issue_monitor.py` (NEW, test) — or extended `test_aa_failure_issue.py`

**Analog:** `tests/test_aa_failure_issue.py`

**Script loading — use `load_script` from shared conftest (NOT the importlib copy in `test_refresh_test_fixtures.py:5-14`):**
```python
# tests/test_aa_failure_issue.py:1-9
"""Tests for the AA-failure monitor issue helper."""

import json
from pathlib import Path
from tests.conftest import load_script

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "aa_failure_issue.py"
_MOD = load_script("aa_failure_issue", _SCRIPT)
```
```python
# tests/conftest.py:148-154
def load_script(name: str, path: Path) -> ModuleType:
    """Import a standalone script as a module without adding it to ``sys.path``."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
```

**Fake-`gh` harness — copy verbatim, then add live-mode `setenv` cases beside the AA ones (never inside the 4 existing tests):**
```python
# tests/test_aa_failure_issue.py:12-28
class _Result:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.stdout = stdout
        self.returncode = returncode


def _record(monkeypatch, issue: list[dict] | None) -> list[tuple]:
    calls: list[tuple] = []

    def fake_gh(*args, body=None):
        calls.append((args, body))
        if args[:2] == ("issue", "list"):
            return _Result(json.dumps(issue or []))
        return _Result()

    monkeypatch.setattr(_MOD, "_gh", fake_gh)
    return calls
```

**Assertion shapes to mirror for live mode (create-with-title/label, update-preserves-started, healthy-close, healthy-noop):**
```python
# tests/test_aa_failure_issue.py:57-69 (create) — live: assert live LABEL/TITLE + FAILED nodeids + RUN_URL in body
def test_no_aa_data_opens_an_issue(monkeypatch) -> None:
    calls = _record(monkeypatch, [])
    monkeypatch.setenv("BENCHMARK_SOURCE", "none")
    monkeypatch.setenv("BENCHMARK_ERROR", "no Artificial Analysis benchmarks returned")
    monkeypatch.delenv("INTELLIGENCE_FETCHED_AT", raising=False)
    monkeypatch.delenv("RUN_URL", raising=False)
    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert _MOD.TITLE in creates[0][0]
    assert _MOD.LABEL in creates[0][0]
```
```python
# tests/test_aa_failure_issue.py:72-88 (close + noop) — live healthy: comment+close, no edit/label-create; healthy without issue: only ("issue","list")
def test_healthy_run_comments_and_closes(monkeypatch) -> None:
    issue = [{"number": 7, "body": "stale", "url": "https://github.com/example/repo/issues/7"}]
    calls = _record(monkeypatch, issue)
    monkeypatch.setenv("BENCHMARK_SOURCE", "aa_cache")
    assert _MOD.main() == 0
    assert any(c[0][:2] == ("issue", "comment") for c in calls)
    assert any(c[0][:2] == ("issue", "close") for c in calls)
```
Also add: skipped/empty live status → no-op (Pitfall P3), and AA-default regression (no `MONITOR_MODE` → existing 4 tests unchanged).

---

### `tests/test_baseline_golden.py` (NEW, test — SC4)

**Analog:** `tests/test_cli.py` select-JSON tests + `tests/conftest.py` `snap_path` fixture

**Fixture injection — use the shared `snap_path` fixture (renamed live fixture round-tripped through `load_snapshot`/`save_snapshot`); do not hand-load JSON:**
```python
# tests/conftest.py:176-192
def create_temp_snapshot(tmp_path: Path) -> Path:
    """Create a temporary snapshot file from the renamed live fixture."""
    snap = load_snapshot(FIXTURES_DIR / "live_snapshot.json")
    snap_path = tmp_path / "snapshot.json"
    save_snapshot(snap, snap_path)
    return snap_path


@pytest.fixture
def snap_path(tmp_path: Path) -> Path:
    """Write the live snapshot fixture to a temporary path."""
    return create_temp_snapshot(tmp_path)
```
`FIXTURES_DIR` is `tests/conftest.py:26`. Helper `run_cli_json` lives at `tests/conftest.py:138-140` (import as existing tests do, e.g. `from tests.conftest import run_cli_json` — check `test_cli.py` imports before writing).

**Exact-tier assertion — copy values/shape (these fictional IDs are the RESEARCH Pattern 7 probe values under publish flags):**
```python
# tests/test_cli.py:169-182
def test_cli_select_json(snap_path, capsys):
    data = run_cli_json(capsys, "select", "--format", "json", "--snapshot", str(snap_path))
    assert data["tiers"]["heavy"] == "opencode-go/india-4"
    assert data["tiers"]["balanced"] == "opencode-go/tango-free"
    assert data["tiers"]["light"] == "opencode-go/tango-free"
    assert data["tiers"]["free"] == "opencode-go/sierra-free"
    assert data["names"]["heavy"] == "India 4"
```

**Schema-version + plan/tier key-set lock — copy from all-plans default test; golden should invoke with PUBLISH flags (below) so the top-level key-set lock is valid:**
```python
# tests/test_cli.py:261-276
def test_cli_select_all_plans_json_by_default(snap_path, capsys):
    data = run_cli_json(
        capsys, "select", "--format", "json", "--snapshot", str(snap_path), "--top-n", "2"
    )
    assert data["schema_version"] == 1
    assert list(data["plans"]) == ["go", "go-plus", "go-teams"]
    for plan, payload in data["plans"].items():
        assert payload["plan"] == plan
        assert set(payload["tiers"]) == {"heavy", "balanced", "light", "free"}
    assert data["tiers"] == data["plans"]["go"]["tiers"]
```

**Publish-flag invocation to mirror for fidelity (planner: golden tiers were probe-verified under these flags; key-set `{excluded, explanations, fallbacks, generated_at, intelligence_fetched_at, names, opencode_fetched_at, plan, plans, profiles, schema_version, settings, snapshot, tiers}` from RESEARCH Pattern 7 only holds WITH `--explain --all-profiles` — the bare default above has no `excluded`/`profiles` at top level, cf. `test_cli.py:181-182`):**
```bash
# .github/workflows/run-optimizer.yml:264-275 (privacy_args + select)
          privacy_args=(--allow-global-region --allow-free-training)
          uv run opencode-go-model-optimizer select "${snapshot_args[@]}" \
            --all-profiles --format json --explain --top-n 3 "${privacy_args[@]}" \
            > out/site/select.json 2> out/select.err || optimizer_status=$?
```
Golden lives on the frozen fixture only — never live fetches (live catalogue drifts legitimately). Refresh = deliberate commit via `scripts/refresh_test_fixtures.py` (below), golden updated in same change (Pitfall P6).

---

### `.github/workflows/publish-pages.yml` (CONDITIONAL fallback only, config/workflow, event-driven)

**Analog:** itself

**Primary path: NO EDIT. Gate that D-08(b) preserves (lines 42–44):**
```yaml
# .github/workflows/publish-pages.yml:42-44
    if: >-
      github.event_name == 'workflow_dispatch' ||
      github.event.workflow_run.conclusion == 'success'
```

**Fallback Pattern 6 (only if V0 smoke shows job-level CoE fails D-08a/b) — minimal change is the `if:` above; last-good protection already exists via artifact-exists gate, reuse don't rebuild (lines 76–84):**
```bash
# .github/workflows/publish-pages.yml:76-84
          artifact_id="$(gh api "repos/${GH_REPO}/actions/runs/${run_id}/artifacts" \
            --jq '.artifacts[] | select(.name == "docs-site") | .id' | head -n 1 || true)"
          if [[ -n "$artifact_id" ]]; then
            echo "has_artifact=true" >> "$GITHUB_OUTPUT"
          else
            echo "has_artifact=false" >> "$GITHUB_OUTPUT"
            echo "::notice::No docs-site artifact was uploaded for run $run_id; skipping Pages deploy."
          fi
```
Fallback gate = `docs-site` artifact present for the run id (artifact only uploads when `optimizer_status == '0'`, `run-optimizer.yml:373`). Planner: do not plan both paths — V0 smoke decides (RESEARCH §D-08 verdict).

---

### `tests/test_aa_failure_issue.py` (GUARDRAIL, test)

**Analog:** itself — verify unchanged; if planner extends this file instead of creating `test_issue_monitor.py`, add new tests after line 88, do not edit lines 31–88.

**Guardrail assertions that must keep passing unmodified (started-marker preservation is the byte-identical-body canary):**
```python
# tests/test_aa_failure_issue.py:31-54 (excerpt)
def test_stale_run_updates_the_single_issue(monkeypatch) -> None:
    issue = [{"number": 7, "body": "**Started failing**: 2026-11-28T00:00:00Z\nold body", ...}]
    calls = _record(monkeypatch, issue)
    monkeypatch.setenv("BENCHMARK_SOURCE", "aa_stale")
    ...
    assert _MOD.main() == 0
    assert "**Started failing**: 2026-11-28T00:00:00Z" in body
    assert not any(c[0][:2] == ("issue", "create") for c in calls)
```
Pitfall P5 warning sign: any edit needed in this file beyond imports/additions = generalization leaked into AA behaviour — stop and fix the script, not the test.

---

### `scripts/refresh_test_fixtures.py` + `tests/fixtures/live_snapshot.json` (CONDITIONAL, utility/data, file-I/O transform)

**Analog:** itself — primary path is verification only (origin-derived URL already correct, no hardcoded owner).

**URL resolution precedence — keep verbatim, do not hardcode `ogmo.dev`/owner (lines 27–32, 51–73):**
```python
# scripts/refresh_test_fixtures.py:27-32
def _pages_snapshot_url(remote_url: str) -> str | None:
    match = _REMOTE_RE.search(remote_url.strip())
    if not match:
        return None
    return f"https://{match['owner']}.github.io/{match['repo']}/snapshot.json"
```
```python
# scripts/refresh_test_fixtures.py:51-59 (docstring states derived URL may redirect to canonical custom domain)
    """Precedence: ``--url``, then ``$OGMO_SNAPSHOT_URL``, then the Pages URL
    derived from this checkout's ``origin`` remote. ... The derived URL may
    redirect to the canonical custom-domain URL; set ``$OGMO_SNAPSHOT_URL``
    to that canonical URL to skip the redirect."""
```

**Rename map — golden IDs originate here; a fixture refresh that adds a live model MUST add a `RENAMES` entry or `rename_snapshot` raises `KeyError` (lines 125–131, Pitfall P6):**
```python
# scripts/refresh_test_fixtures.py:112-114, 125-131
    "minimax-m4": ("india-4", "India 4"),
    "subq-savant-1.4-free": ("sierra-free", "Sierra Free"),
    "muse-ember-1.1-free": ("tango-free", "Tango Free"),
        if real_id not in RENAMES:
            raise KeyError(f"no fictional rename for live model {real_id!r}; add it to RENAMES")
```
Fixture itself: `tests/fixtures/live_snapshot.json` line 2 `"schema_version": 4` (snapshot v4 ≠ published `select.json` `schema_version: 1` — golden asserts the latter).

---

## Shared Patterns

### Permissions / auth (least-privilege job tokens)
**Source:** `live-tests` lines 72–73 (`contents: read` only, key-less — `tests/live/conftest.py:29-31` strips `AA_API_KEY`), `monitor-aa` lines 397–399
**Apply to:** hardened `live-tests` (unchanged perms) + new `monitor-live` (gains `issues: write` only)
```yaml
# .github/workflows/run-optimizer.yml:72-73 (live-tests)
    permissions:
      contents: read
# .github/workflows/run-optimizer.yml:397-399 (monitor jobs)
    permissions:
      contents: read
      issues: write
```
**Token/env passing:** via `env:` block only (`GH_TOKEN`/`GH_REPO`/`RUN_URL`, lines 407–409) — never `${{ }}` inline in `run:` shell (script-injection guard, RESEARCH Security V5). Issue bodies via stdin `--body-file -` (`aa_failure_issue.py:125-127`).

### Error handling (collect → summarize → explicit fail; monitors best-effort)
**Source:** `.github/workflows/ci.yml:26-52,110-114`; `.github/workflows/run-optimizer.yml:380-386`; `scripts/aa_failure_issue.py:6-7,91-128` (`main()` always `return 0`)
**Apply to:** `live-tests` retry/summary/artifact/fail ordering; generalized monitor (both modes)
```yaml
# .github/workflows/run-optimizer.yml:380-386
      - name: Fail if the optimizer failed
        if: steps.optimizer.outputs.optimizer_status != '0'
        env:
          OPTIMIZER_STATUS: ${{ steps.optimizer.outputs.optimizer_status }}
        run: |
          echo "::error::Optimizer failed (status=$OPTIMIZER_STATUS); no site was deployed."
          exit 1
```

### Neutral-vs-failure reporting (reference only — untouched this phase)
**Source:** `scripts/pareto_check.py:23`
**Apply to:** nothing new; cited so planner does not disturb PR path (exit `4` neutral, exit `1` failure)
```python
# scripts/pareto_check.py:23
    verdict = "success" if a.status == "0" else "neutral" if a.status == "4" else "failure"
```

### Env/output passing between jobs
**Source:** `run-optimizer.yml:226-235` (`GITHUB_OUTPUT` heredoc, see above), `monitor-aa` env block lines 406–413
**Apply to:** `live-tests` → `monitor-live` (`live_status` output + multiline `LIVE_FAILURES` via `<<EOF` heredoc)

### Offline test doubles (fake `gh`, shared fixtures, script loader)
**Source:** `tests/test_aa_failure_issue.py:18-28` (`_record`), `tests/conftest.py:26,138-154,176-192` (`FIXTURES_DIR`, `run_cli_json`, `load_script`, `snap_path`)
**Apply to:** `tests/test_issue_monitor.py` and `tests/test_baseline_golden.py` — reuse, do not reinvent private copies (except the `_record` harness which existing tests define locally per-file; mirror it).

## No Analog Found

| File / Artifact | Role | Data Flow | Reason |
|---|---|---|---|
| V0 D-08 smoke procedure (plan verification steps, not a committed file) | test (manual/API) | event-driven | No in-repo precedent for job-level `continue-on-error` check rendering; RESEARCH §Validation V0 specifies the `gh api …/jobs` + `gh run view` assertions. Planner writes smoke steps in plan; result gates Pattern 6 fallback. |
| REQ-009 one-off verification (grep/Pages/resolver commands in PR description) | — (verification) | file-I/O read-only | Ponytail default per CONTEXT discretion: no standing CI guard file. Commands verified in RESEARCH Validation row V4 (`git grep dbensmith`, `gh api repos/ogmodev/ogmo/pages`). |
| `needs.live-tests.result` semantics under job-level CoE | — | event-driven | Undocumented upstream (RESEARCH Pitfall P4/A2); no in-repo analog — only step-level CoE examples exist (`ci.yml:28,35,42,49`). Mitigation has an analog (explicit `GITHUB_OUTPUT`, above); reliance on `result` does not. |

## Metadata

**Analog search scope:** `.github/workflows/` (4 workflows + setup-env action), `scripts/` (`aa_failure_issue.py`, `refresh_test_fixtures.py`, `pareto_check.py`), `tests/` (`test_*.py`, `conftest.py`, `live/conftest.py`)
**Files scanned:** 4 workflows, 3 scripts, 17 `tests/test_*.py` files (glob-verified); deep-read 8 analog files
**Tracked-source gate:** `git ls-files` verified non-empty for every analog path named above; new files (`test_baseline_golden.py`, `test_issue_monitor.py`) confirmed not-yet-existing as expected
**Pattern extraction date:** 2026-12-17
