"""Markdown renderer for the Docsify data index page (data.md)."""

from __future__ import annotations

from typing import Any

from opencode_go_model_optimizer.formatters.markdown import (
    render_markdown_table,
    render_provenance_line,
)
from opencode_go_model_optimizer.ingest.models import PLANS
from opencode_go_model_optimizer.timestamps import read_provenance

from .common import (
    _join_lines,
    _meta_lines,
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
    provenance = read_provenance(select_payload)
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
    lines.extend(_meta_lines(run_url=run_url, site_base=site_base, include_pages_home=True))

    pages_rows = [
        [
            "[Home](_home.md)",
            "Latest picks, why each tier won, and this run's settings",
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
    plan_rows = [
        [
            f"[plans/{plan}.json](plans/{plan}.json ':ignore')",
            f"`{plan}` alias: top-3 choices per tier",
        ]
        for plan in PLANS
    ]
    artifact_rows = [
        [
            "[select.json](select.json ':ignore')",
            "All-plan consumer payload (`plans` map, each with picks, names, fallbacks and explanations)",
        ],
        ["[rank.json](rank.json ':ignore')", "Every model ranked by Pareto efficiency"],
        ["[models.json](models.json ':ignore')", "Status and AA ranking of every catalogue model"],
        *plan_rows,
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

    lines.extend(["- **GitHub Repository**: {{REPO_URL}}", ""])
    sections = [
        ("## Rendered pages", ["Page", "Contents"], pages_rows),
        ("## Other choices and raw data", ["Artifact", "Contents"], artifact_rows),
        ("## Charts (SVG)", ["Chart", "Contents"], chart_rows),
        ("## Data sources", ["Source", "Used for", "Notes"], source_rows),
    ]
    for heading, headers, rows in sections:
        lines.extend([heading, "", *render_markdown_table(headers, rows), ""])
    lines.extend(
        [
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
    return _join_lines(lines, mode="rstrip")
