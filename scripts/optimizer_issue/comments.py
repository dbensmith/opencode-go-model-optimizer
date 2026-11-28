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

from .common import _read_optional_text, _render_select_json_table, stale_banner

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
    outcomes = {key: outcomes.get(key) or "unknown" for key, *_ in _CI_STEPS}

    marker = (
        f"<!-- ci-job-results-comment:commit={sha} -->"
        if sha
        else "<!-- ci-job-results-comment -->"
    )
    lines = [marker, "## CI Job Results", ""]
    if run_url:
        lines.append(f"- **Workflow Run**: {run_url}")
    if sha:
        lines.append(f"- **Commit**: `{sha}`")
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
        log_file = ci_path / f"{key}.txt"
        if log_file.is_file():
            text = log_file.read_text(encoding="utf-8", errors="replace")
            details = render_details_block(
                f"<code>{label}</code> output",
                text,
                open_by_default=(outcomes[key] != "success"),
            )
            if details:
                lines.extend([*details, ""])
    return "\n".join(lines).strip() + "\n"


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
    marker = (
        f"<!-- optimizer-output-comment:commit={sha} -->"
        if sha
        else "<!-- optimizer-output-comment -->"
    )
    ok = str(status) == "0"
    unavailable = str(status) == "4"
    failed = not ok and not unavailable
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
    if run_url:
        lines.append(f"- **Workflow Run**: {run_url}")
    if sha:
        lines.append(f"- **Commit**: `{sha}`")
    if status is not None:
        status_text = str(status)
        if status_text == "0":
            result = "PASS"
        elif status_text == "4":
            result = "**UNAVAILABLE** (transient AA failure, exit `4`)"
        else:
            result = f"**FAILED** (exit `{status_text}`)**"
        lines.append(f"- **Result**: {result}")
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
        lines.extend(["", "*Source: Artificial Analysis (artificialanalysis.ai)*"])
    return "\n".join(lines).strip() + "\n"
