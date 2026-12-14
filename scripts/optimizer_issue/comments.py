"""PR comment renderers for CI job results and optimizer output."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from opencode_go_model_optimizer.formatters.markdown import (
    render_details_block,
    render_markdown_table,
    render_provenance_line,
)
from opencode_go_model_optimizer.timestamps import read_provenance

from .common import (
    _aa_source_lines,
    _join_lines,
    _meta_lines,
    _pareto_outcome,
    _pareto_result_text,
    _read_optional_text,
    _render_select_json_table,
    stale_banner,
)

_CI_STEPS = (
    (
        "format",
        "Check code formatting (`ruff format --check`)",
        "Format",
        "ruff format",
        "ruff format --check",
    ),
    ("lint", "Lint with ruff (`ruff check`)", "Lint", "ruff check", "ruff check"),
    (
        "pytest",
        "Run test suite with coverage (`pytest`)",
        "Pytest",
        "pytest",
        "pytest --cov",
    ),
    ("build", "Verify package build (`uv build`)", "Build", "uv build", "uv build"),
)

CI_STEP_KEYS = tuple(k for k, *_ in _CI_STEPS)


def _comment_marker(name: str, sha: str | None) -> str:
    """Render a PR-comment dedup marker, commit-scoped when a SHA is available."""
    return f"<!-- {name}:commit={sha} -->" if sha else f"<!-- {name} -->"


def _ci_status_class(outcome: str) -> str:
    low = outcome.strip().lower()
    if low == "success":
        return "success"
    if low in ("failure", "failed", "error"):
        return "failure"
    return "other"


def render_ci_comment_markdown(
    ci_dir: str | Path,
    run_url: str | None = None,
    sha: str | None = None,
    outcomes: dict[str, str] | None = None,
) -> str:
    """Render CI comment markdown using out/ci/ log files and outcomes."""
    ci_path = Path(ci_dir)
    outcomes = outcomes or {}
    outcomes = {key: outcomes.get(key) or "unknown" for key in CI_STEP_KEYS}

    marker = _comment_marker("ci-job-results-comment", sha)
    lines = [marker, "## CI Job Results", ""]
    lines.extend(_meta_lines(run_url=run_url, sha=sha))
    if run_url or sha:
        lines.append("")

    nodes = " --> ".join(
        f'{node}["{command}: {outcomes[key]}"]' for key, _, node, command, _ in _CI_STEPS
    )
    classes = "\n".join(
        f"    class {node} {_ci_status_class(outcomes[key])};" for key, _, node, _, _ in _CI_STEPS
    )
    lines.extend(
        [
            *render_markdown_table(
                ["Step", "Status"],
                [[label, f"`{outcomes[key]}`"] for key, label, _, _, _ in _CI_STEPS],
            ),
            "",
            "```mermaid",
            "flowchart LR",
            f"    {nodes}",
            "    classDef success fill:#d1fae5,stroke:#059669,stroke-width:2px,color:#065f46;",
            "    classDef failure fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#991b1b;",
            "    classDef other fill:#f3f4f6,stroke:#9ca3af,stroke-width:2px,color:#374151;",
            classes,
            "```",
            "",
        ]
    )

    for key, _, _, _, label in _CI_STEPS:
        text = _read_optional_text(ci_path / f"{key}.txt")
        if text:
            details = render_details_block(
                f"<code>{label}</code> output",
                text,
                open_by_default=(outcomes[key] != "success"),
            )
            if details:
                lines.extend([*details, ""])
    return _join_lines(lines, mode="strip")


def render_optimizer_output_comment(
    *,
    select_payload: dict[str, Any] | None = None,
    stderr_text: str | Path | None = None,
    status: str | int | None = None,
    run_url: str | None = None,
    sha: str | None = None,
    fetch_log: str | Path | None = None,
    snapshot_payload: dict[str, Any] | None = None,
) -> str:
    """Render a PR comment showing the optimizer's single Pareto-only output."""
    marker = _comment_marker("optimizer-output-comment", sha)
    outcome = _pareto_outcome(status)
    ok = outcome == "ok"
    unavailable = outcome == "unavailable"
    failed = outcome == "failed"
    payload = select_payload or {}
    info = payload.get("snapshot") or (snapshot_payload or {}).get("metadata") or {}
    benchmark_source = info.get("benchmark_source", "none")

    lines = [marker]
    lines.extend(stale_banner(payload, snapshot_payload))
    lines.extend(
        [
            "## Optimizer Tier Selections",
            "",
            f"- {render_provenance_line(read_provenance(payload), code=True)}",
            f"- **Benchmarks**: `{benchmark_source}`",
        ]
    )
    lines.extend(_meta_lines(run_url=run_url, sha=sha))
    if status is not None:
        lines.append(f"- **Result**: {_pareto_result_text(status, success_label='PASS')}")
    lines.append("")

    if unavailable:
        lines.extend(
            [
                "> [!NOTE]",
                "> **Pareto calculation temporarily unavailable (transient Artificial Analysis failure).** "
                "See the stderr below.",
                "",
            ]
        )
    elif failed:
        lines.extend(
            [
                "> [!CAUTION]",
                f"> **Pareto calculation failed (exit `{status}`).** See the stderr below.",
                "",
            ]
        )

    if (ok or unavailable) and payload:
        table, _ = _render_select_json_table(payload, include_aa=True)
        lines.extend(table)
    else:
        message = (
            "No selection output: no AA data could be retrieved for this run."
            if unavailable
            else "The optimizer produced no selection output."
        )
        lines.append(message)

    stderr = _read_optional_text(stderr_text)
    if stderr.strip():
        lines.extend(
            ["", *render_details_block("Optimizer stderr", stderr, open_by_default=failed)]
        )

    fetch_text = _read_optional_text(fetch_log)
    if fetch_text.strip():
        details = render_details_block("Snapshot fetch log", fetch_text, open_by_default=failed)
        if details:
            lines.extend(["", *details])

    if benchmark_source in ("aa_live", "aa_cache", "aa_stale"):
        lines.extend(_aa_source_lines(rule=False))
    return _join_lines(lines, mode="strip")
