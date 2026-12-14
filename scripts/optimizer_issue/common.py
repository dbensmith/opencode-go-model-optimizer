"""Shared formatting, URL, catalog, and JSON loading helpers."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from html import escape
from pathlib import Path
from typing import Any, Literal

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
    format_turn_cost,
    render_markdown_table,
    render_mermaid_pie,
    render_provenance_line,
    render_run_settings_lines,
)
from opencode_go_model_optimizer.ingest.models import PLANS
from opencode_go_model_optimizer.numbers import finite_float, finite_float_or_zero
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


def _plan_artifact_rows(make_row: Callable[[str], list[str]]) -> list[list[str]]:
    """Generate one published-plan row per plan in ``PLANS`` using a surface's row shape."""
    return [make_row(plan) for plan in PLANS]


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


def _tier_parts(
    payload: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Return ``(tiers, explanations, fallbacks)`` maps from a select payload."""
    return (
        payload.get("tiers") or {},
        payload.get("explanations") or {},
        payload.get("fallbacks") or {},
    )


def _explanation(explanations: dict[str, Any], tier: str) -> dict[str, Any]:
    """Return one tier's explanation dict, or an empty dict when absent."""
    return explanations.get(tier) or {}


def _tier_pick_id(tier: str, explanations: dict[str, Any], tiers: dict[str, Any]) -> str:
    """Return a tier's explanation id, selected id, or the empty-tier marker."""
    return str(explanations.get(tier, {}).get("model_id") or tiers.get(tier) or "None")


def _model_quality(m: dict[str, Any]) -> float:
    """Read effective quality from a serialized model entry."""
    return finite_float_or_zero(m.get("effective_quality"))


def _ordered_tiers(explanations: dict[str, Any], tiers: dict[str, Any]) -> list[str]:
    """Order tiers according to STANDARD_TIERS, preserving any extra explanation keys."""
    ordered = [t for t in STANDARD_TIERS if t in explanations or t in tiers]
    for tier in explanations:
        if tier not in ordered:
            ordered.append(tier)
    return ordered


def _explanation_values(ex: dict[str, Any]) -> dict[str, str]:
    """Format one explanation/model dict's display values, preserving per-site semantics.

    ``burn`` is 1dp and ``burn2`` is 2dp; ``turn`` is ``-`` on a miss while
    ``turn_or_zero`` is ``$0.0000`` on a miss (via an explicit ``or 0.0``).
    """
    ex = ex or {}
    turn_cost = ex.get("turn_cost_usd")
    return {
        "allowance": format_allowance_value(ex.get("monthly_allowance")),
        "output": format_cost_value(ex.get("output_cost_per_1m")),
        "context": format_int(ex.get("context")),
        "burn": format_burn(ex.get("quota_burn_pct")),
        "burn2": format_burn(ex.get("quota_burn_pct"), 2),
        "turn": format_turn_cost(turn_cost),
        "turn_or_zero": format_turn_cost(turn_cost or 0.0),
        "iq": format_float(ex.get("aa_iq"), 1),
        "engineering": format_float(ex.get("aa_engineering"), 1),
        "speed": format_float(ex.get("speed_tps"), 1),
        "bpe": format_float(ex.get("bpe"), 3),
        "pareto": format_pareto(ex.get("is_pareto")),
        "multiplier": format_multiplier(ex.get("price_multiplier"), ex.get("next_price_change")),
    }


def _select_json_table_data(
    payload: dict[str, Any], *, include_aa: bool
) -> tuple[list[str], list[list[str]], bool]:
    """Return headers, raw cells and AA presence for a select JSON payload."""
    tiers, explanations, _ = _tier_parts(payload)
    headers = ["Tier", "Model ID", "Allowance", "Output Cost", "Context"]
    if include_aa:
        headers.extend(["AA IQ", "AA Engineering", "Speed (tok/s)", "BPE", "Pareto"])
    headers.extend(["Burn %", "Turn Cost", "Price x"])

    saw_aa = False
    rows: list[list[str]] = []
    for tier in _ordered_tiers(explanations, tiers):
        ex = _explanation(explanations, tier)
        values = _explanation_values(ex)
        model_id = _tier_pick_id(tier, explanations, tiers)
        if any(ex.get(k) is not None for k in ("aa_iq", "aa_engineering", "speed_tps")):
            saw_aa = True
        row = [
            tier,
            model_id,
            values["allowance"],
            values["output"],
            values["context"],
        ]
        if include_aa:
            row.extend(
                [
                    values["iq"],
                    values["engineering"],
                    values["speed"],
                    values["bpe"],
                    values["pareto"],
                ]
            )
        row.extend(
            [
                values["burn"],
                values["turn"],
                values["multiplier"],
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


def _meta_lines(
    *,
    run_url: str | None = None,
    sha: str | None = None,
    site_base: str | None = None,
    include_pages_home: bool = False,
    include_data_link: bool = False,
) -> list[str]:
    """Render the trailing run/commit/site metadata lines shared by report headers."""
    lines: list[str] = []
    if run_url:
        lines.append(f"- **Workflow Run**: {run_url}")
    if sha:
        lines.append(f"- **Commit**: `{sha}`")
    if site_base:
        if include_pages_home:
            lines.append(f"- **GitHub Pages**: {site_base}")
        if include_data_link:
            lines.append(f"- **All data & other choices**: {_site_page(site_base, 'data')}")
    return lines


def _pareto_outcome(status: str | int | None) -> str:
    """Classify a Pareto exit status as ``ok``, ``unavailable``, or ``failed``."""
    text = str(status)
    if text == "0":
        return "ok"
    if text == "4":
        return "unavailable"
    return "failed"


def _pareto_result_text(
    status: str | int | None,
    *,
    success_label: str,
    transient_text: str = "AA failure",
    failed_suffix: str = "**",
) -> str:
    """Render the per-surface Pareto result label for an exit status.

    Surfaces differ only in the success label, the transient-failure wording,
    and a trailing ``**`` on the failure label; those are parameters here.
    """
    outcome = _pareto_outcome(status)
    if outcome == "ok":
        return success_label
    if outcome == "unavailable":
        return f"**UNAVAILABLE** (transient {transient_text}, exit `4`)"
    return f"**FAILED** (exit `{status}`){failed_suffix}"


def _join_lines(lines: list[str], *, mode: Literal["strip", "rstrip", "keep"]) -> str:
    """Join rendered lines with a trailing newline, applying the site's trim mode."""
    text = "\n".join(lines)
    if mode == "strip":
        return text.strip() + "\n"
    if mode == "rstrip":
        return text.rstrip() + "\n"
    return text + "\n"


def _aa_source_lines(*, rule: bool) -> list[str]:
    """Render the Artificial Analysis attribution lines, with or without the rule above."""
    source = "*Source: Artificial Analysis (artificialanalysis.ai)*"
    return ["", "---", source] if rule else ["", source]


def _render_report_header(
    heading: str,
    payload: dict[str, Any],
    *,
    run_url: str | None = None,
    site_base: str | None = None,
    include_pages_home: bool = False,
    pareto_status: str | None = None,
    include_settings: bool = True,
) -> list[str]:
    """Render the common metadata header shared by run summaries and analysis pages.

    ``pareto_status`` is an already-rendered Pareto result label (see
    ``_pareto_result_text``), or ``None`` to omit the line.
    """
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
    if pareto_status is not None:
        lines.append(f"- **Pareto**: {pareto_status}")
    lines.extend(
        _meta_lines(
            run_url=run_url,
            site_base=site_base,
            include_pages_home=include_pages_home,
            include_data_link=True,
        )
    )
    if include_settings:
        lines.extend(_format_settings_lines(payload))
    return lines


def _ranked_catalog_cells(m: dict[str, Any]) -> list[str]:
    """Extract cell values for one full-catalog markdown table row."""
    model_id = m["full_id"]
    tier = m.get("tier", "-")
    values = _explanation_values(m)
    bpe_s = values["bpe"]
    iq_s = values["iq"]
    eng_s = values["engineering"]
    burn_s = format_burn(_model_burn_pct(m))
    allowance_s = values["allowance"]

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
        has_bm = _has_benchmarks(m)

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


def _write_text(path: str | Path, content: str) -> None:
    """Write text to a file, creating parent directories. Non-atomic; no newline is added."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")


def _write_json(path: str | Path, obj: Any) -> None:
    """Write an object as indented JSON with a trailing newline."""
    _write_text(path, json.dumps(obj, indent=2) + "\n")


def _load_optional_json(path: str | None) -> Any:
    """Load JSON from a non-empty file, or ``None`` when missing/empty. Invalid JSON raises."""
    if path and (json_path := Path(path)).is_file() and json_path.stat().st_size:
        return _load_json(path)
    return None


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
    tiers, explanations, _ = _tier_parts(select_payload)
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
        chosen_tier = selected[model_id][0] if model_id in selected else None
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
