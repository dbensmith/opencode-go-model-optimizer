#!/usr/bin/env python3
"""Render GitHub-pretty markdown from opencode-go-model-optimizer JSON and script output."""

from __future__ import annotations

import argparse
import json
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
    render_issue_markdown,
    render_optimizer_output_comment,
)
from optimizer_issue.common import (  # noqa: E402
    _load_json,
    _load_rank_models,
    _read_optional_text,
    build_models_rows,
)

__all__ = [
    "generate_analysis_svgs",
    "main",
    "parse_args",
    "render_analysis_markdown",
    "render_ci_comment_markdown",
    "render_data_markdown",
    "render_issue_markdown",
    "render_optimizer_output_comment",
]

_OPTIONAL_FLAGS: tuple[tuple[str, str], ...] = (
    ("--select-json", "Path to select --format json --explain file"),
    ("--rank-json", "Path to rank --format json file"),
    ("--snapshot-json", "Optional path to snapshot.json for catalogue-wide metadata"),
    ("--script-output", "Optional path to full script output (stdout/stderr)"),
    ("--run-url", "Optional GitHub Actions run URL"),
    ("--ci-dir", "Optional path to CI logs directory (out/ci)"),
    ("--select-stderr", "Path to optimizer stderr for the PR comment"),
    ("--select-status", "Optimizer exit status for the PR comment"),
    ("--fetch-log", "Optional path to fetch.log for the PR comment"),
    ("--sha", "Optional commit SHA for CI report"),
    ("--free-matrix-json", "Optional path to free matrix JSON list file"),
    ("--site-url", "Optional published GitHub Pages site URL (full dataset location)"),
    ("--analysis-output", "Optional path to write analysis.md"),
    ("--charts-dir", "Optional directory to output generated SVG analysis charts"),
    ("--data-output", "Optional path to write the all-data index page (data.md)"),
    ("--models-output", "Optional path to write the all-models JSON file"),
    (
        "--readme-output",
        "Optional path to write the Docsify picks page with one tab per plan",
    ),
)


def _write_text(path: str | Path, content: str) -> None:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render GitHub-pretty markdown from optimizer JSON and script output, "
        "CI results, or the optimizer PR comment."
    )
    for flag, help_text in _OPTIONAL_FLAGS:
        parser.add_argument(flag, default=None, help=help_text)
    for step in ("format", "lint", "pytest", "build"):
        parser.add_argument(
            f"--{step}-outcome", default="unknown", help=f"{step.capitalize()} step outcome"
        )
    parser.add_argument(
        "--plan-json",
        action="append",
        default=[],
        help="Repeatable PLAN=PATH for per-plan payloads",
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


def _load_inputs(args: argparse.Namespace) -> dict[str, Any]:
    """Load the shared inputs used by the run summary and Docsify pages."""
    return {
        "select_payload": _load_optional_json(args.select_json),
        "rank_models": _load_rank_models(args.rank_json),
        "snapshot_payload": _load_optional_json(args.snapshot_json),
        "script_output": _read_optional_text(args.script_output),
        "run_url": args.run_url or None,
        "site_url": args.site_url or None,
    }


def _render_primary_markdown(
    args: argparse.Namespace, inputs: dict[str, Any]
) -> tuple[str | None, bool]:
    """Render the requested markdown, returning it and whether it is a PR comment."""
    if args.ci_dir:
        outcomes = {s: getattr(args, f"{s}_outcome") for s in ("format", "lint", "pytest", "build")}
        return (
            render_ci_comment_markdown(
                ci_dir=args.ci_dir, run_url=args.run_url, sha=args.sha, outcomes=outcomes
            ),
            False,
        )

    if args.select_status is not None or args.select_stderr:
        return (
            render_optimizer_output_comment(
                select_payload=inputs["select_payload"],
                stderr_text=args.select_stderr,
                status=args.select_status,
                run_url=args.run_url or None,
                sha=args.sha or None,
                fetch_log=args.fetch_log,
                snapshot_payload=inputs["snapshot_payload"],
            ),
            True,
        )

    if inputs["select_payload"] is not None:
        return (
            render_issue_markdown(
                inputs["select_payload"],
                rank_models=inputs["rank_models"],
                script_output=inputs["script_output"],
                run_url=args.run_url or None,
                site_url=args.site_url or None,
                snapshot_payload=inputs["snapshot_payload"],
                pareto_status=args.select_status,
            ),
            False,
        )
    return None, False


def _write_site_pages(args: argparse.Namespace, inputs: dict[str, Any]) -> None:
    select_payload = inputs["select_payload"]
    if select_payload is None:
        return
    if args.analysis_output:
        free_matrix = _load_optional_json(args.free_matrix_json)
        analysis_md = render_analysis_markdown(
            select_payload=select_payload,
            rank_models=inputs["rank_models"],
            plan_payloads=_load_plan_payloads(args.plan_json) or None,
            free_matrix=free_matrix,
            run_url=args.run_url or None,
            charts_dir=args.charts_dir,
            site_url=args.site_url or None,
            snapshot_payload=inputs["snapshot_payload"],
        )
        _write_text(args.analysis_output, analysis_md)
    if args.data_output:
        data_md = render_data_markdown(
            select_payload,
            inputs["rank_models"],
            site_url=args.site_url or None,
            run_url=args.run_url or None,
            snapshot_payload=inputs["snapshot_payload"],
        )
        _write_text(args.data_output, data_md)
    if args.models_output:
        rows = build_models_rows(select_payload, inputs["rank_models"], inputs["snapshot_payload"])
        _write_text(args.models_output, json.dumps(rows, indent=2) + "\n")
    if args.readme_output:
        readme_md = render_issue_markdown(
            select_payload,
            rank_models=inputs["rank_models"],
            script_output=inputs["script_output"],
            run_url=args.run_url or None,
            site_url=args.site_url or None,
            snapshot_payload=inputs["snapshot_payload"],
            pareto_status=args.select_status,
            plan_tabs=True,
            compact=True,
        )
        _write_text(args.readme_output, readme_md)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    inputs = _load_inputs(args)
    markdown, is_comment = _render_primary_markdown(args, inputs)
    if markdown is None:
        sys.stderr.write(
            "Error: one of --select-json, --ci-dir, or PR comment "
            "status/stderr flags with JSON inputs must be specified.\n"
        )
        return 1

    if not is_comment:
        _write_site_pages(args, inputs)

    if args.output:
        _write_text(args.output, markdown)
    else:
        sys.stdout.write(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
