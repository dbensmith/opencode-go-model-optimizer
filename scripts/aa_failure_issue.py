#!/usr/bin/env python3
"""Maintain the single GitHub issue that tracks monitor failures.

Default (``MONITOR_MODE`` unset or ``aa``) tracks Artificial Analysis
failures; ``MONITOR_MODE=live`` tracks live-contract-test failures. The
issue is opened or updated while the tracked signal is unhealthy, and
closed with a comment once a run reports healthy. Every command is
best-effort: the optimizer run must stay green regardless of this script.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime

LABEL = "aa-failure"
TITLE = "Artificial Analysis intelligence data is stale"
LIVE_LABEL = "live-contract-failure"
LIVE_TITLE = "Live contract tests are failing"
STARTED_MARKER = "**Started failing**:"
HEALTHY_SOURCES = {"aa_live", "aa_cache"}


class _GhListError(RuntimeError):
    """``gh issue list`` failed; distinct from "no open issue exists"."""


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
            f"aa_failure_issue: gh {' '.join(args[:2])} rc={result.returncode}: "
            f"{result.stderr.strip()}",
            file=sys.stderr,
        )
    return result


def _age(timestamp: str) -> str:
    """Human-readable age of an ISO 8601 UTC timestamp."""
    try:
        then = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return "unknown"
    if then.tzinfo is None:
        then = then.replace(tzinfo=UTC)
    seconds = max(0, int((datetime.now(UTC) - then).total_seconds()))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    return f"{days}d {hours}h" if days else f"{hours}h {rest // 60}m"


def _open_issue(label: str = LABEL) -> dict[str, object] | None:
    """Return the open issue carrying the dedicated label, if any."""
    result = _gh(
        "issue",
        "list",
        "--state",
        "open",
        "--label",
        label,
        "--limit",
        "1",
        "--json",
        "number,body,url",
    )
    if result.returncode != 0:
        raise _GhListError(f"gh issue list failed (rc={result.returncode})")
    try:
        issues = json.loads(result.stdout or "[]")
    except ValueError as exc:
        raise _GhListError(f"gh issue list returned unparseable JSON: {exc}") from exc
    if not isinstance(issues, list) or (issues and not isinstance(issues[0], dict)):
        raise _GhListError("gh issue list did not return a JSON list of issues")
    return issues[0] if issues else None


def _started_failing(body: str) -> str:
    """Keep the original failure timestamp when updating an existing issue."""
    for line in body.splitlines():
        if line.startswith(STARTED_MARKER):
            value = line[len(STARTED_MARKER) :].strip()
            if value:
                return value
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _live_issue_body(failures: str, run_url: str, started: str) -> str:
    return "\n".join(
        [
            "The latest scheduled live contract test run failed (after one in-job retry).",
            "",
            f"{STARTED_MARKER} {started}",
            "**Failures**:",
            failures or "(no FAILED/ERROR lines recorded; see the run log)",
            f"**Latest run**: {run_url or 'unknown'}",
            "",
            "This issue is updated automatically by `run-optimizer.yml` and closes "
            "when the live contract tests pass again.",
        ]
    )


def _main_live() -> int:
    live_status = (os.environ.get("LIVE_STATUS") or "").strip().lower()
    failures = os.environ.get("LIVE_FAILURES") or ""
    if not live_status and (os.environ.get("LIVE_JOB_RESULT") or "").strip().lower() in {
        "failure",
        "cancelled",
    }:
        live_status = "failure"
        failures = failures or "(live-tests job failed before reporting; see the run log)"
    run_url = os.environ.get("RUN_URL") or ""
    try:
        issue = _open_issue(LIVE_LABEL)
    except _GhListError as exc:
        print(f"aa_failure_issue: {exc}; not creating a duplicate issue", file=sys.stderr)
        return 0

    if live_status == "success":
        if issue is not None:
            number = issue["number"]
            _gh(
                "issue",
                "comment",
                str(number),
                "--body",
                "Live contract tests recovered (passing again). Closing this issue. "
                f"Latest run: {run_url or 'unknown'}",
            )
            _gh("issue", "close", str(number))
        return 0

    if live_status != "failure":
        return 0

    _gh(
        "label",
        "create",
        LIVE_LABEL,
        "--color",
        "fbca04",
        "--description",
        "Live contract tests are failing",
    )
    started = (
        _started_failing(str(issue.get("body") or ""))
        if issue is not None
        else _started_failing("")
    )
    body = _live_issue_body(failures, run_url, started)
    if issue is not None:
        _gh("issue", "edit", str(issue["number"]), "--body-file", "-", body=body)
    else:
        _gh(
            "issue",
            "create",
            "--title",
            LIVE_TITLE,
            "--label",
            LIVE_LABEL,
            "--body-file",
            "-",
            body=body,
        )
    return 0


def main() -> int:
    mode = (os.environ.get("MONITOR_MODE") or "aa").strip().lower()
    if mode == "live":
        return _main_live()
    if mode != "aa":
        print(f"aa_failure_issue: unknown MONITOR_MODE {mode!r}; no-op", file=sys.stderr)
        return 0
    source = os.environ.get("BENCHMARK_SOURCE") or "none"
    error = os.environ.get("BENCHMARK_ERROR") or ""
    fetched_at = os.environ.get("INTELLIGENCE_FETCHED_AT") or ""
    run_url = os.environ.get("RUN_URL") or ""
    transient = os.environ.get("BENCHMARK_ERROR_TRANSIENT", "").lower() == "true"
    try:
        issue = _open_issue()
    except _GhListError as exc:
        print(f"aa_failure_issue: {exc}; not creating a duplicate issue", file=sys.stderr)
        return 0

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
    started = (
        _started_failing(str(issue.get("body") or ""))
        if issue is not None
        else _started_failing("")
    )
    body = _issue_body(error, fetched_at, run_url, started, transient)
    if issue is not None:
        _gh("issue", "edit", str(issue["number"]), "--body-file", "-", body=body)
    else:
        _gh("issue", "create", "--title", TITLE, "--label", LABEL, "--body-file", "-", body=body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
