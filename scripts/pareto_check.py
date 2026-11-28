#!/usr/bin/env python3
"""Report the Pareto method as its own check so transient AA outages stay non-fatal.

Shared by run-optimizer.yml and pr-ci.yml. This script never fails the step: a
check-run API error (fork PR or read-only token) is reported only as a warning.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import subprocess
import sys
from pathlib import Path

CHECK_NAME = "Pareto (Artificial Analysis)"
NEUTRAL_STATUS = "4"


def _read_reason(path: str | None) -> str:
    """Return the most specific line from a captured Pareto stderr file."""
    if not path:
        return ""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _escape_workflow_command(value: str) -> str:
    """Escape GitHub workflow-command data so a reason cannot inject a command."""
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _conclusion(status: str | None) -> tuple[str, str]:
    """Map the Pareto exit status to a check-run conclusion and summary."""
    if status == "0":
        return "success", "Pareto calculation succeeded."
    if status == NEUTRAL_STATUS:
        return "neutral", "Pareto calculation unavailable (transient Artificial Analysis failure)."
    return "failure", f"Pareto calculation failed (exit {status or 'unknown'})."


def _create_check_run(repo: str, head_sha: str, conclusion: str, summary: str) -> bool:
    """Create the dedicated Pareto check run; warn instead of failing on API errors."""
    cmd = [
        "gh",
        "api",
        f"repos/{repo}/check-runs",
        "-f",
        f"name={CHECK_NAME}",
        "-f",
        f"head_sha={head_sha}",
        "-f",
        "status=completed",
        "-f",
        f"conclusion={conclusion}",
        "-f",
        f"output[title]={CHECK_NAME}",
        "-f",
        f"output[summary]={summary}",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"::warning::Could not create Pareto check run (non-fatal): {exc}")
        return False
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout).split())[:300]
        print(f"::warning::Could not create Pareto check run (non-fatal): {detail}")
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", default=None, help="Pareto exit status from the optimizer step")
    parser.add_argument(
        "--reason-file", default=None, help="File holding the Pareto failure reason"
    )
    parser.add_argument("--head-sha", default=None, help="Commit SHA to attach the check run to")
    parser.add_argument("--repo", default=None, help="owner/repo for the check-run API")
    args = parser.parse_args(argv)

    # A successful run writes method telemetry to stderr; that is not a failure reason.
    reason = _read_reason(args.reason_file) if args.status not in (None, "0") else ""
    conclusion, base_summary = _conclusion(args.status)
    summary = f"{base_summary}\n\nReason: {reason}" if reason else base_summary

    if args.status == NEUTRAL_STATUS:
        detail = reason or "transient Artificial Analysis failure"
        print(f"::warning title=Pareto unavailable::{_escape_workflow_command(detail)}")
    elif args.status is not None and args.status not in ("0", NEUTRAL_STATUS):
        print(f"::error::Pareto calculation failed (exit {args.status}).")

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with (
            contextlib.suppress(OSError),
            Path(summary_path).open("a", encoding="utf-8") as handle,
        ):
            handle.write(f"### {CHECK_NAME}\n\n{summary}\n\n")

    if args.repo and args.head_sha:
        _create_check_run(args.repo, args.head_sha, conclusion, summary)
    else:
        print("::warning::Skipping Pareto check run (repo or head SHA unavailable).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
