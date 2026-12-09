"""Shared formatting, URL, catalog, and JSON loading helpers."""

from __future__ import annotations

import json
import math
from html import escape
from pathlib import Path
from typing import Any

from opencode_go_model_optimizer.engine.tiers import STANDARD_TIERS
from opencode_go_model_optimizer.formatters.markdown import (
    format_allowance_value,
    format_burn,
    format_cost_value,
    format_float,
    format_int,
    format_multiplier,
    format_pareto,
    format_privacy,
    is_number,
    render_markdown_table,
    render_mermaid_pie,
    render_provenance_line,
    render_run_settings_lines,
)
from opencode_go_model_optimizer.numbers import finite_float
from opencode_go_model_optimizer.timestamps import format_age, read_provenance

_RANKED_CATALOG_COLUMN_NAMES = (
    "Rank",
    "Model ID",
    "Tier",
    "BPE",
    "AA IQ",
    "Engineering",
    "Burn %",
    "Allowance",
    "Output Cost",
    "Context",
    "Release",
    "Privacy",
)


def _normalize_site_url(site_url: str | None) -> str | None:
    """Return a GitHub Pages base URL with exactly one trailing slash, or None."""
    if not site_url or not site_url.strip():
        return None
    return site_url.strip().rstrip("/") + "/"


def _site_file(site_url: str, path: str) -> str:
    """Absolute link to a published file under the GitHub Pages base URL."""
    return f"{site_url}{path.lstrip('/')}"


def _site_page(site_url: str, page: str) -> str:
    """Docsify hash route for a rendered Markdown page on GitHub Pages."""
    return f"{site_url}#/{page.lstrip('/')}"


def _model_burn_pct(m: dict[str, Any]) -> float | None:
    """Extract composite burn percentage from a serialized rank row."""
    return finite_float(m.get("composite_burn_pct"))


def _short_model_id(model_id: Any) -> str:
    """Return a model id without the provider prefix."""
    return str(model_id).removeprefix("opencode-go/")


def _short_id(m: dict[str, Any]) -> str:
    """Return a rank row's model id without the provider prefix."""
    return _short_model_id(m["full_id"])


def _has_benchmarks(m: dict[str, Any]) -> bool:
    """Return whether a serialized model or explanation has AA benchmark data."""
    return m.get("aa_iq") is not None or m.get("aa_engineering") is not None


def _tier_pick_id(tier: str, explanations: dict[str, Any], tiers: dict[str, Any]) -> str:
    """Return a tier's explanation id, selected id, or the empty-tier marker."""
    return str(explanations.get(tier, {}).get("model_id") or tiers.get(tier) or "None")


def _model_quality(m: dict[str, Any]) -> float:
    """Read effective quality from a serialized model entry."""
    return finite_float(m.get("effective_quality")) or 0.0


def _ordered_tiers(explanations: dict[str, Any], tiers: dict[str, Any]) -> list[str]:
    """Order tiers according to STANDARD_TIERS, preserving any extra explanation keys."""
    ordered = [t for t in STANDARD_TIERS if t in explanations or t in tiers]
    for tier in explanations:
        if tier not in ordered:
            ordered.append(tier)
    return ordered


def _select_json_table_data(
    payload: dict[str, Any], *, include_aa: bool
) -> tuple[list[str], list[list[str]], bool]:
    """Return headers, raw cells and AA presence for a select JSON payload."""
    explanations = payload.get("explanations") or {}
    tiers = payload.get("tiers") or {}
    headers = ["Tier", "Model ID", "Allowance", "Output Cost", "Context"]
    if include_aa:
        headers.extend(["AA IQ", "AA Engineering", "Speed (tok/s)", "BPE", "Pareto"])
    headers.extend(["Burn %", "Turn Cost", "Price x"])

    saw_aa = False
    rows: list[list[str]] = []
    for tier in _ordered_tiers(explanations, tiers):
        ex = explanations.get(tier) or {}
        model_id = _tier_pick_id(tier, explanations, tiers)
        if any(ex.get(k) is not None for k in ("aa_iq", "aa_engineering", "speed_tps")):
            saw_aa = True
        turn_cost = ex.get("turn_cost_usd")
        row = [
            tier,
            model_id,
            format_allowance_value(ex.get("monthly_allowance")),
            format_cost_value(ex.get("output_cost_per_1m")),
            format_int(ex.get("context")),
        ]
        if include_aa:
            row.extend(
                [
                    format_float(ex.get("aa_iq"), 1),
                    format_float(ex.get("aa_engineering"), 1),
                    format_float(ex.get("speed_tps"), 1),
                    format_float(ex.get("bpe"), 3),
                    format_pareto(ex.get("is_pareto")),
                ]
            )
        row.extend(
            [
                format_burn(ex.get("quota_burn_pct")),
                f"${turn_cost:.4f}" if is_number(turn_cost) else "-",
                format_multiplier(ex.get("price_multiplier"), ex.get("next_price_change")),
            ]
        )
        rows.append(row)
    return headers, rows, saw_aa


def _render_select_json_table(
    payload: dict[str, Any], *, include_aa: bool
) -> tuple[list[str], bool]:
    """Render a select JSON payload's tier choices, returning lines and AA metric presence."""
    headers, rows, saw_aa = _select_json_table_data(payload, include_aa=include_aa)
    markdown_rows = [[f"**{row[0]}**", f"`{row[1]}`", *row[2:]] for row in rows]
    return render_markdown_table(headers, markdown_rows), saw_aa


def render_html_table(
    headers: list[str],
    rows: list[list[str]],
    *,
    code_columns: tuple[int, ...] = (),
) -> str:
    """Render a plain HTML table with escaped cells and optional <code> columns."""
    head = "".join(f"<th>{escape(str(cell))}</th>" for cell in headers)
    body_rows: list[str] = []
    for row in rows:
        cells: list[str] = []
        for index, cell in enumerate(row):
            text = escape(str(cell))
            cells.append(
                f"<td><code>{text}</code></td>" if index in code_columns else f"<td>{text}</td>"
            )
        body_rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"


def _format_settings_lines(
    payload: dict[str, Any],
    *,
    settings: dict[str, Any] | None = None,
) -> list[str]:
    """Render Run Settings lines from payload settings or an explicit override."""
    effective_settings = (payload.get("settings") or {}) if settings is None else settings
    if not effective_settings:
        return []
    return [
        "",
        *render_run_settings_lines(effective_settings, heading="### Run Settings"),
    ]


def _render_report_header(
    heading: str,
    payload: dict[str, Any],
    *,
    run_url: str | None,
    site_base: str | None,
    include_pages_home: bool,
) -> list[str]:
    """Render the common metadata header shared by run summaries and analysis pages."""
    plan = payload["plan"]
    stamp = read_provenance(payload)
    snapshot = payload["snapshot"]
    snap_source = snapshot["source"]
    benchmark_source = snapshot["benchmark_source"]

    lines = [
        heading,
        "",
        f"- {render_provenance_line(stamp, code=True)}",
        f"- **Plan**: `{plan}` | **Snapshot**: `{snap_source}` | **Benchmarks**: `{benchmark_source}`",
    ]
    if run_url:
        lines.append(f"- **Workflow Run**: {run_url}")
    if site_base:
        if include_pages_home:
            lines.append(f"- **GitHub Pages**: {site_base}")
        lines.append(f"- **All data & other choices**: {_site_page(site_base, 'data')}")
    lines.extend(_format_settings_lines(payload))
    return lines


def _ranked_catalog_cells(m: dict[str, Any]) -> list[str]:
    """Extract cell values for one full-catalog markdown table row."""
    model_id = m["full_id"]
    tier = m.get("tier", "-")
    bpe_s = format_float(m.get("bpe"), 3)
    iq_s = format_float(m.get("aa_iq"), 1)
    eng_s = format_float(m.get("aa_engineering"), 1)
    burn_s = format_burn(_model_burn_pct(m))
    allowance_s = format_allowance_value(m.get("monthly_allowance"))

    output_s = "Free" if m.get("is_zero_cost") else format_cost_value(m["cost"]["output"])

    ctx_s = format_int(m["limit"]["context"])

    rank_val = m.get("rank")
    rank_s = str(rank_val) if rank_val is not None else "-"

    release = m.get("release_date") or "-"
    priv = format_privacy(m.get("privacy"))
    return [
        rank_s,
        f"`{model_id}`",
        str(tier),
        bpe_s,
        iq_s,
        eng_s,
        burn_s,
        allowance_s,
        output_s,
        ctx_s,
        str(release),
        priv,
    ]


def _render_ranked_catalog_rows(rank_models: list[dict[str, Any]]) -> list[str]:
    """Render the full ranked catalog Markdown table and composition pie chart."""
    lines = render_markdown_table(
        _RANKED_CATALOG_COLUMN_NAMES,
        [_ranked_catalog_cells(m) for m in rank_models],
    )
    lines.extend(_catalog_composition_pie_lines(rank_models))
    return lines


def _render_full_catalog_section(
    heading: str,
    rank_models: list[dict[str, Any]],
    *,
    command: str | None = None,
    chart: str | None = None,
) -> list[str]:
    """Render a ranked catalog heading, optional preamble, table, pie, and chart."""
    lines = [heading, ""]
    if command:
        lines.extend([f"All {len(rank_models)} models evaluated by `{command}`.", ""])
    lines.extend(_render_ranked_catalog_rows(rank_models))
    if chart:
        lines.extend(["", f"![Catalog Ranking Breakdown](charts/{chart})"])
    return lines


def _catalog_composition_pie_lines(rank_models: list[dict[str, Any]]) -> list[str]:
    """Mermaid pie block summarizing the catalog by eligibility & frontier status."""
    if not rank_models:
        return []
    pareto_count = 0
    paid_non_frontier_count = 0
    free_count = 0
    unbenchmarked_count = 0

    for m in rank_models:
        is_pareto = bool(m.get("is_pareto"))
        is_zero = bool(m.get("is_zero_cost"))
        has_bm = m.get("aa_iq") is not None or m.get("aa_engineering") is not None

        if is_pareto:
            pareto_count += 1
        elif is_zero:
            free_count += 1
        elif has_bm:
            paid_non_frontier_count += 1
        else:
            unbenchmarked_count += 1

    pie_lines = render_mermaid_pie(
        "Catalog composition by status",
        [
            ("Pareto Frontier", pareto_count),
            ("Paid (Non-Frontier)", paid_non_frontier_count),
            ("Free / Zero-Cost", free_count),
            ("Unbenchmarked Paid", unbenchmarked_count),
        ],
    )
    return ["", *pie_lines] if pie_lines else []


def _load_json(path: str | Path) -> Any:
    """Load JSON from a file."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _read_optional_text(path: str | Path | None) -> str:
    """Read a text file, returning an empty string when it is missing."""
    if not path or not (file_path := Path(path)).is_file():
        return ""
    return file_path.read_text(encoding="utf-8", errors="replace")


def _load_rank_models(path: str | None) -> list[dict[str, Any]]:
    """Load the ``models`` list from a ``rank --format json`` object."""
    if not path:
        return []
    rank_data = _load_json(path)
    if not isinstance(rank_data, dict):
        return []
    return rank_data.get("models") or []


def stale_banner(
    payload: dict[str, Any], snapshot_payload: dict[str, Any] | None = None
) -> list[str]:
    """Render a warning banner when the published picks use stale AA intelligence."""
    snapshot = (snapshot_payload or {}).get("metadata") or {}
    info = payload.get("snapshot") or snapshot
    if info.get("benchmark_source") != "aa_stale":
        return []
    error = info.get("benchmark_error") or "Artificial Analysis fetch failed"
    fetched = (
        payload.get("intelligence_fetched_at")
        or (snapshot_payload or {}).get("intelligence_fetched_at")
        or info.get("intelligence_fetched_at")
        or "unknown"
    )
    return [
        "> [!WARNING]",
        "> ## Intelligence rankings outdated",
        f"> Artificial Analysis could not be refreshed: `{error}`.",
        f"> Serving cached intelligence from `{fetched}` ({format_age(fetched)} old). "
        "Tier picks are valid but based on stale intelligence data.",
        "",
    ]


def _model_id(row: dict[str, Any]) -> str:
    """Normalize a rank/snapshot model row to the full model id used by select output."""
    model_id = str(row.get("full_id") or row.get("id") or "")
    if not model_id:
        return ""
    return model_id if "/" in model_id else f"opencode-go/{model_id}"


def _snapshot_models(snapshot_payload: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Index snapshot models by full id for catalogue-wide lookups."""
    models = (snapshot_payload or {}).get("models") or []
    return {_model_id(m): m for m in models if _model_id(m)}


def _eligible_reason(
    model_id: str,
    rank_by_id: dict[str, dict[str, Any]],
    selected_ids: set[str],
) -> str:
    """Explain why an eligible catalogue model was not chosen for any tier."""
    row = rank_by_id.get(model_id) or {}
    if row.get("is_pareto") is False:
        return "dominated on the Pareto frontier"
    if _has_benchmarks(row) is False:
        return "no AA ranking; not eligible for a paid tier"
    if row.get("is_zero_cost"):
        return "not the newest eligible free model"

    def rank_of(mid: str) -> float:
        value = (rank_by_id.get(mid) or {}).get("rank")
        return float(value) if isinstance(value, int) else math.inf

    better = [mid for mid in selected_ids if mid != model_id and rank_of(mid) < rank_of(model_id)]
    if better:
        return f"outranked by `{min(better, key=rank_of)}`"
    if selected_ids:
        return f"outranked by `{sorted(selected_ids)[0]}`"
    return "not selected"


def build_models_rows(
    select_payload: dict[str, Any],
    rank_models: list[dict[str, Any]],
    snapshot_payload: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Describe every catalogue model with its selection status and AA ranking.

    Combines the select ``--explain`` payload (``tiers``, ``explanations``,
    ``excluded``), the rank JSON and, when available, the normalized snapshot so
    dropped and unranked models are named too.
    """
    tiers = select_payload.get("tiers") or {}
    explanations = select_payload.get("explanations") or {}
    excluded = {
        str(item.get("model_id")): "; ".join(str(r) for r in item.get("reasons") or [])
        for item in select_payload.get("excluded") or []
    }
    rank_by_id = {_model_id(m): m for m in rank_models if _model_id(m)}
    snapshot_by_id = _snapshot_models(snapshot_payload)
    selected: dict[str, list[str]] = {}
    for tier, full_id in tiers.items():
        if full_id:
            selected.setdefault(str(full_id), []).append(tier)

    model_ids = set(selected) | set(excluded) | set(rank_by_id)
    if snapshot_payload is not None:
        model_ids |= set(snapshot_by_id)

    rows: list[dict[str, Any]] = []
    for model_id in sorted(model_ids):
        rank_row = rank_by_id.get(model_id) or {}
        chosen_tier = next((t for t, mid in tiers.items() if mid == model_id), None)
        ex = explanations.get(chosen_tier) or {}
        snap_row = snapshot_by_id.get(model_id) or {}
        aa = rank_row or snap_row or ex
        if model_id in selected:
            status = "selected"
            reason = f"selected for {', '.join(selected[model_id])}"
        elif model_id in excluded:
            status = "dropped"
            reason = excluded[model_id] or "excluded by filters"
        else:
            status = "eligible"
            reason = _eligible_reason(model_id, rank_by_id, set(selected))
        rows.append(
            {
                "model_id": model_id,
                "name": rank_row.get("name") or ex.get("name") or snap_row.get("name") or "",
                "status": status,
                "tiers": selected.get(model_id, []),
                "aa_ranking": bool(_has_benchmarks(aa)) if aa else None,
                "rank": rank_row.get("rank"),
                "reason": reason,
            }
        )
    return rows


def render_models_table(rows: list[dict[str, Any]]) -> list[str]:
    """Render the all-models table as Markdown lines."""
    table_rows = [
        [
            f"`{row['model_id']}`",
            str(row["name"] or "-"),
            row["status"],
            ", ".join(row["tiers"]) or "-",
            "yes" if row["aa_ranking"] else "unknown" if row["aa_ranking"] is None else "no",
            str(row["rank"]) if row["rank"] is not None else "-",
            row["reason"],
        ]
        for row in rows
    ]
    return render_markdown_table(
        ["Model ID", "Name", "Status", "Tier(s)", "AA ranking", "Rank", "Why"],
        table_rows,
    )
