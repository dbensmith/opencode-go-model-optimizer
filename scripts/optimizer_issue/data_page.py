"""Markdown renderer for the Docsify data index page (data.md)."""

from __future__ import annotations

from typing import Any

from opencode_go_model_optimizer.formatters.markdown import (
    render_markdown_table,
    render_provenance_line,
)

from .common import (
    _normalize_site_url,
    _site_file,
    build_models_rows,
    render_models_table,
    stale_banner,
)


def render_data_markdown(
    select_payload: dict[str, Any],
    rank_models: list[dict[str, Any]] | None = None,
    site_url: str | None = None,
    run_url: str | None = None,
    snapshot_payload: dict[str, Any] | None = None,
) -> str:
    """Render the data index page, including the status of every catalogue model."""
    site_base = _normalize_site_url(site_url)
    provenance = {
        key: select_payload.get(key)
        for key in ("generated_at", "opencode_fetched_at", "intelligence_fetched_at")
    }
    lines = stale_banner(select_payload, snapshot_payload)
    lines.extend(
        [
            "# OpenCode Go Model Optimizer — All Data & Other Choices",
            "",
            "This page indexes every artifact published by the latest optimizer run. It includes",
            "the status of **every** model in the catalogue: selected, eligible but not selected,",
            "and excluded, with its reason.",
            "",
        ]
    )
    if any(provenance.values()):
        lines.append(f"- {render_provenance_line(provenance, code=True)}")
    if run_url:
        lines.append(f"- **Workflow Run**: {run_url}")
    if site_base:
        lines.append(f"- **GitHub Pages**: {site_base}")

    pages_rows = [
        [
            "[Latest tier selections](README.md)",
            "Final `heavy`, `balanced`, `light` and `free` picks",
        ],
        [
            "[Live Pareto analysis & plans](analysis.md)",
            "Frontier, quality/value bands, free-tier matrix, multi-plan top-3 fallbacks, and the full ranked catalog",
        ],
        [
            "[Getting started](getting-started.md)",
            "Install the CLI, run a selection and read the tiers",
        ],
        [
            "[CLI reference](reference/cli.md)",
            "Every command, option, exit code and environment variable",
        ],
        [
            "[JSON output reference](reference/outputs.md)",
            "Payload fields, privacy records and published artifacts",
        ],
    ]
    artifact_rows = [
        [
            "[select.json](select.json ':ignore')",
            "All-plan consumer payload (`plans` map, each with picks, names, fallbacks and explanations)",
        ],
        ["[rank.json](rank.json ':ignore')", "Every model ranked by Pareto efficiency"],
        ["[models.json](models.json ':ignore')", "Status and AA ranking of every catalogue model"],
        [
            "[plans/go.json](plans/go.json ':ignore')",
            "`go` alias: top-3 choices per tier",
        ],
        [
            "[plans/go-plus.json](plans/go-plus.json ':ignore')",
            "`go-plus` alias: top-3 choices per tier",
        ],
        [
            "[plans/go-teams.json](plans/go-teams.json ':ignore')",
            "`go-teams` alias: top-3 choices per tier",
        ],
        ["[table.txt](table.txt ':ignore')", "Human-readable ASCII table output"],
        [
            "[free-matrix.json](free-matrix.json ':ignore')",
            "Free-tier picks under every privacy/region flag combination",
        ],
        [
            "[snapshot.json](snapshot.json ':ignore')",
            "Normalized ingest snapshot: catalogue, docs pricing/privacy/request estimates, models.dev metadata, and Artificial Analysis benchmarks when enabled",
        ],
        [
            "[full-output.txt](full-output.txt ':ignore')",
            "Full stdout/stderr from the optimizer script",
        ],
        [
            "[fetch-log.txt](fetch-log.txt ':ignore')",
            "Ingest warnings and provenance messages from the snapshot fetch",
        ],
    ]
    chart_rows = [
        [
            "[pareto-frontier.svg](charts/pareto-frontier.svg ':ignore')",
            "Effective quality vs quota burn with frontier and value bands",
        ],
        [
            "[catalog-ranking.svg](charts/catalog-ranking.svg ':ignore')",
            "Ranked model catalog with benchmark scores and burn",
        ],
        [
            "[multi-plan-comparison.svg](charts/multi-plan-comparison.svg ':ignore')",
            "Monthly allowance vs quota burn across plans and paid tiers",
        ],
    ]
    source_rows = [
        [
            "OpenCode catalogue (API/CLI)",
            "Model IDs, providers, canonical IDs, status, token prices, multipliers",
            "Fetched live each run",
        ],
        [
            "OpenCode docs",
            "Monthly plan allowances, privacy/training rules, request estimates",
            "Fetched live each run",
        ],
        [
            "models.dev",
            "Release dates, context windows, max output tokens",
            "`opencode-go` provider only",
        ],
        [
            "Artificial Analysis",
            "IQ, engineering capability, output speed",
            "Only when benchmarks are available; always attributed",
        ],
    ]

    lines.extend(
        [
            "- **GitHub Repository**: {{REPO_URL}}",
            "",
            "## Rendered pages",
            "",
            *render_markdown_table(["Page", "Contents"], pages_rows),
            "",
            "## Other choices and raw data",
            "",
            *render_markdown_table(["Artifact", "Contents"], artifact_rows),
            "",
            "## Charts (SVG)",
            "",
            *render_markdown_table(["Chart", "Contents"], chart_rows),
            "",
            "## Data sources",
            "",
            *render_markdown_table(["Source", "Used for", "Notes"], source_rows),
            "",
            "The normalized snapshot records the URL, HTTP status, fetch time, sha256, and byte length",
            "for each source. Raw response bodies are never published.",
            "",
            "## All models in the catalogue",
            "",
            f"Every model found in the catalogue for plan `{select_payload.get('plan', 'go')}`, "
            "including models with no AA ranking. A machine-readable copy is published as `models.json`.",
            "",
            *render_models_table(
                build_models_rows(select_payload, rank_models or [], snapshot_payload)
            ),
            "",
        ]
    )
    if site_base:
        quick_links = [
            "## Quick links",
            "",
            f"- **Ranked catalog**: {_site_file(site_base, 'rank.json')}",
            f"- **All models with status**: {_site_file(site_base, 'models.json')}",
            f"- **Raw normalized snapshot**: {_site_file(site_base, 'snapshot.json')}",
            "",
        ]
        lines.extend(quick_links)
    return "\n".join(lines).rstrip() + "\n"
