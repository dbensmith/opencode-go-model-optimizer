#!/usr/bin/env python3
"""Render GitHub-pretty markdown from opencode-go-model-optimizer JSON and script output."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

# Ensure scripts/ is importable both on direct CLI runs and importlib file loads.
_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from optimizer_issue import (  # noqa: E402
    generate_analysis_svgs,
    render_analysis_markdown,
    render_ci_comment_markdown,
    render_data_markdown,
    render_dual_issue_markdown,
    render_dual_optimizer_output_comment,
)
from optimizer_issue.common import (  # noqa: E402
    _load_json,
    _load_rank_models,
    _read_optional_text,
)

from opencode_go_model_optimizer.timestamps import read_provenance  # noqa: E402

__all__ = [
    "generate_analysis_svgs",
    "main",
    "parse_args",
    "render_analysis_markdown",
    "render_ci_comment_markdown",
    "render_data_markdown",
    "render_dual_issue_markdown",
    "render_dual_optimizer_output_comment",
]

_OPTIONAL_FLAGS: tuple[tuple[str, str], ...] = (
    ("--pareto-json", "Path to Pareto select --format json --explain file"),
    ("--allowance-json", "Path to Allowance select --format json --explain file"),
    ("--pareto-rank-json", "Path to Pareto rank --format json file"),
    ("--allowance-rank-json", "Path to Allowance rank --format json file"),
    ("--pareto-error", "Path to Pareto failure output file when Pareto failed"),
    ("--snapshot-json", "Optional path to snapshot.json for dual-method provenance"),
    ("--script-output", "Optional path to full script output (stdout/stderr)"),
    ("--run-url", "Optional GitHub Actions run URL"),
    ("--ci-dir", "Optional path to CI logs directory (out/ci)"),
    ("--pareto-stderr", "Path to Pareto stderr for the dual PR comment"),
    ("--allowance-stderr", "Path to Allowance stderr for the dual PR comment"),
    ("--pareto-status", "Pareto exit status for dual PR comment"),
    ("--allowance-status", "Allowance exit status for dual PR comment"),
    ("--fetch-log", "Optional path to fetch.log for dual PR comment"),
    ("--sha", "Optional commit SHA for CI report"),
    ("--free-matrix-json", "Optional path to free matrix JSON list file"),
    ("--site-url", "Optional published GitHub Pages site URL (full dataset location)"),
    ("--analysis-output", "Optional path to write analysis.md"),
    ("--charts-dir", "Optional directory to output generated SVG analysis charts"),
    ("--data-output", "Optional path to write the all-data index page (data.md)"),
)


def _write_text(path: str | Path, content: str) -> None:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render GitHub-pretty markdown from optimizer JSON and script output, "
        "CI results, or the dual optimizer PR comment."
    )
    for flag, help_text in _OPTIONAL_FLAGS:
        parser.add_argument(flag, default=None, help=help_text)
    for step in ("format", "lint", "pytest", "build"):
        parser.add_argument(
            f"--{step}-outcome", default="unknown", help=f"{step.capitalize()} step outcome"
        )
    parser.add_argument(
        "--benchmarks",
        default=None,
        choices=["live", "cache", "unavailable"],
        help="Benchmark availability shown in the optimizer output comment header",
    )
    parser.add_argument(
        "--pareto-plan-json",
        action="append",
        default=[],
        help="Repeatable PLAN=PATH for Pareto per-plan payloads",
    )
    parser.add_argument(
        "--allowance-plan-json",
        action="append",
        default=[],
        help="Repeatable PLAN=PATH for Allowance per-plan payloads",
    )
    parser.add_argument(
        "-o", "--output", default=None, help="Output markdown path (default: stdout)"
    )
    return parser.parse_args(argv)


def _load_plan_payloads(items: list[str]) -> dict[str, dict[str, Any]]:
    payloads: dict[str, dict[str, Any]] = {}
    for item in items:
        name, separator, path = item.partition("=")
        if separator and path and Path(path).is_file():
            payloads[name] = _load_json(path)
    return payloads


def _load_optional_json(path: str | None) -> Any:
    if path and (json_path := Path(path)).is_file() and json_path.stat().st_size:
        return _load_json(path)
    return None


def _load_dual_inputs(args: argparse.Namespace) -> dict[str, Any]:
    """Load the shared inputs used by the run summary and Docsify pages."""
    return {
        "pareto_payload": _load_optional_json(args.pareto_json),
        "allowance_payload": _load_json(args.allowance_json),
        "pareto_rank_models": _load_rank_models(args.pareto_rank_json),
        "allowance_rank_models": _load_rank_models(args.allowance_rank_json),
        "snapshot_payload": _load_optional_json(args.snapshot_json),
        "pareto_error": _read_optional_text(args.pareto_error),
        "script_output": _read_optional_text(args.script_output),
        "run_url": args.run_url or None,
        "site_url": args.site_url or None,
        "pareto_status": args.pareto_status,
    }


def _render_primary_markdown(
    args: argparse.Namespace,
) -> tuple[str | None, dict[str, Any] | None]:
    if args.ci_dir:
        outcomes = {s: getattr(args, f"{s}_outcome") for s in ("format", "lint", "pytest", "build")}
        return (
            render_ci_comment_markdown(
                ci_dir=args.ci_dir, run_url=args.run_url, sha=args.sha, outcomes=outcomes
            ),
            None,
        )

    # Only the PR-comment inputs select comment mode; --pareto-status is also
    # passed by the scheduled workflow so its issue summary can label exit 4.
    if args.pareto_stderr or args.allowance_stderr:
        md = render_dual_optimizer_output_comment(
            pareto_payload=_load_optional_json(args.pareto_json),
            allowance_payload=_load_optional_json(args.allowance_json),
            pareto_stderr=args.pareto_stderr,
            allowance_stderr=args.allowance_stderr,
            pareto_status=args.pareto_status,
            allowance_status=args.allowance_status,
            run_url=args.run_url or None,
            sha=args.sha or None,
            benchmarks=args.benchmarks or None,
            fetch_log=args.fetch_log or None,
        )
        return md, None

    if args.allowance_json:
        inputs = _load_dual_inputs(args)
        return render_dual_issue_markdown(**inputs), inputs

    return None, None


def _write_site_pages(args: argparse.Namespace, inputs: dict[str, Any]) -> None:
    select_payload = inputs["pareto_payload"] or inputs["allowance_payload"]
    pareto_ok = bool(args.pareto_json and Path(args.pareto_json).is_file())
    if args.analysis_output:
        plan_payloads = _load_plan_payloads(args.pareto_plan_json)
        allowance_plan_payloads = _load_plan_payloads(args.allowance_plan_json)
        free_matrix = _load_optional_json(args.free_matrix_json)
        analysis_md = render_analysis_markdown(
            select_payload=select_payload,
            rank_models=inputs["pareto_rank_models"] or [],
            plan_payloads=plan_payloads or None,
            free_matrix=free_matrix,
            run_url=args.run_url or None,
            charts_dir=args.charts_dir,
            site_url=args.site_url or None,
            pareto_error=inputs["pareto_error"],
            allowance_select_payload=inputs["allowance_payload"],
            allowance_rank_models=inputs["allowance_rank_models"],
            allowance_plan_payloads=allowance_plan_payloads or None,
        )
        _write_text(args.analysis_output, analysis_md)

    if args.data_output:
        data_md = render_data_markdown(
            site_url=args.site_url or None,
            provenance=read_provenance(select_payload),
            run_url=args.run_url or None,
            pareto_ok=pareto_ok,
            allowance_select_payload=inputs["allowance_payload"],
        )
        _write_text(args.data_output, data_md)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    markdown, dual_inputs = _render_primary_markdown(args)
    if markdown is None:
        sys.stderr.write(
            "Error: one of --allowance-json, --ci-dir, or dual PR comment "
            "status/stderr flags with JSON inputs must be specified.\n"
        )
        return 1

    if (
        args.allowance_json
        and dual_inputs is not None
        and (args.analysis_output or args.data_output)
    ):
        _write_site_pages(args, dual_inputs)

    if args.output:
        _write_text(args.output, markdown)
    else:
        sys.stdout.write(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
