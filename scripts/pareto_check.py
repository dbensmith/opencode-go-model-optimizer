#!/usr/bin/env python3
"""Report Pareto as its own check; transient AA outages stay non-fatal (never fails)."""

import argparse
import contextlib
import os
import subprocess
from pathlib import Path

NAME = "Pareto (Artificial Analysis)"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("--status", "--reason-file", "--head-sha", "--repo"):
        parser.add_argument(flag)
    a = parser.parse_args(argv)

    reason = ""
    if a.status not in (None, "0") and a.reason_file and Path(a.reason_file).is_file():
        lines = Path(a.reason_file).read_text(errors="replace").strip().splitlines()
        reason = lines[-1] if lines else ""
    verdict = "success" if a.status == "0" else "neutral" if a.status == "4" else "failure"
    summary = {
        "success": "Pareto calculation succeeded.",
        "neutral": "Pareto calculation unavailable (transient Artificial Analysis failure).",
    }.get(verdict, f"Pareto calculation failed (exit {a.status or 'unknown'}).")
    if reason:
        summary += f"\n\nReason: {reason}"
    if a.status == "4":
        escaped = reason.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::warning title=Pareto unavailable::{escaped or 'transient AA failure'}")
    elif a.status not in (None, "0", "4"):
        print(f"::error::Pareto calculation failed (exit {a.status}).")

    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with contextlib.suppress(OSError), Path(summary_path).open("a") as handle:
            handle.write(f"### {NAME}\n\n{summary}\n\n")

    if a.repo and a.head_sha:
        cmd = ["gh", "api", f"repos/{a.repo}/check-runs"]
        for field in (
            f"name={NAME}",
            f"head_sha={a.head_sha}",
            "status=completed",
            f"conclusion={verdict}",
            f"output[title]={NAME}",
            f"output[summary]={summary}",
        ):
            cmd += ["-f", field]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
            failure, detail = result.returncode != 0, (result.stderr or result.stdout).strip()[:200]
        except OSError as exc:
            failure, detail = True, str(exc)
        if failure:
            print(f"::warning::Could not create Pareto check run (non-fatal): {detail}")


if __name__ == "__main__":
    main()
