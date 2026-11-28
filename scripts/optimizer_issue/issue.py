"""Markdown renderer for the Actions run summary and Docsify README."""

from __future__ import annotations

from typing import Any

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
    render_details_block,
    render_markdown_table,
    render_mermaid_flowchart,
    render_mermaid_xychart,
    render_provenance_line,
    sanitize_mermaid_id,
)
from opencode_go_model_optimizer.numbers import finite_float
from opencode_go_model_optimizer.timestamps import read_provenance

from .common import (
    _format_settings_lines,
    _has_benchmarks,
    _normalize_site_url,
    _ordered_tiers,
    _render_full_catalog_section,
    _render_select_json_table,
    _short_model_id,
    _site_file,
    _site_page,
    _tier_pick_id,
    stale_banner,
)


def _is_active_tier(tier: str, explanations: dict[str, Any], tiers: dict[str, Any]) -> bool:
    return _tier_pick_id(tier, explanations, tiers) != "None"


def _tier_flowchart_label(tier: str, explanations: dict[str, Any], tiers: dict[str, Any]) -> str:
    pick = _tier_pick_id(tier, explanations, tiers)
    if pick == "None":
        return f"{tier}: None"
    ex = explanations.get(tier) or {}
    clean_id = _short_model_id(pick)
    allow_str = format_allowance_value(ex.get("monthly_allowance"))
    burn_val = ex.get("quota_burn_pct")
    burn_part = f"{burn_val:.1f}% burn" if is_number(burn_val) else "- burn"
    return f"{tier}: {clean_id} ({allow_str}, {burn_part})"


def _series(explanations: dict[str, Any], tiers: list[str], key: str) -> list[float]:
    return [round(finite_float(explanations.get(t, {}).get(key)) or 0.0, 1) for t in tiers]


def _render_benchmark_xychart(
    ordered_tiers: list[str],
    explanations: dict[str, Any],
    tiers: dict[str, Any],
) -> list[str]:
    active = [t for t in ordered_tiers if _is_active_tier(t, explanations, tiers)]
    chart_tiers = [
        t
        for t in active
        if _has_benchmarks(explanations.get(t, {}) or {})
        or (is_number(explanations.get(t, {}).get("quota_burn_pct")) and t != "free")
    ]
    chart_tiers = chart_tiers or active
    if not chart_tiers:
        return []
    return [
        "",
        *render_mermaid_xychart(
            "Tier Comparison: Benchmark Scores vs Quota Burn %",
            chart_tiers,
            y_axis='"Score / Burn %" 0 --> 100',
            bars=[_series(explanations, chart_tiers, k) for k in ("aa_iq", "aa_coding")],
            lines_series=[_series(explanations, chart_tiers, "quota_burn_pct")],
        ),
    ]


def _render_allowance_xychart(
    ordered_tiers: list[str],
    explanations: dict[str, Any],
    tiers: dict[str, Any],
) -> list[str]:
    paid = [t for t in ordered_tiers if t != "free" and _is_active_tier(t, explanations, tiers)]
    if not paid:
        return []
    return [
        "",
        *render_mermaid_xychart(
            "Paid Tier Allowance vs Output Cost",
            paid,
            y_axis='"Allowance ($) / Cost ($/1M)"',
            bars=[_series(explanations, paid, "monthly_allowance")],
            lines_series=[_series(explanations, paid, "output_cost_per_1m")],
        ),
    ]


def _render_visual_tier_summary(
    plan: str,
    ordered_tiers: list[str],
    explanations: dict[str, Any],
    tiers: dict[str, Any],
) -> list[str]:
    if not ordered_tiers or not any(_is_active_tier(t, explanations, tiers) for t in ordered_tiers):
        return []

    edges = [
        ("Root", sanitize_mermaid_id(t, "T_"), _tier_flowchart_label(t, explanations, tiers))
        for t in ordered_tiers
    ]
    lines = [
        "",
        "#### Visual Tier Summary",
        "",
        *render_mermaid_flowchart([("Root", plan)], edges),
    ]

    has_benchmarks = any(_has_benchmarks(explanations.get(t, {}) or {}) for t in ordered_tiers)
    has_burn_or_allow = any(
        is_number(explanations.get(t, {}).get(k))
        for t in ordered_tiers
        for k in ("quota_burn_pct", "monthly_allowance")
    )
    if has_benchmarks:
        lines.extend(_render_benchmark_xychart(ordered_tiers, explanations, tiers))
    elif has_burn_or_allow:
        lines.extend(_render_allowance_xychart(ordered_tiers, explanations, tiers))
    return lines


def _render_tier_explanations(
    ordered_tiers: list[str], explanations: dict[str, Any], tiers: dict[str, Any]
) -> list[str]:
    lines = [
        "",
        "### Update Explanation",
        "",
        "Selected with Bidirectional Pareto Efficiency (BPE) over Artificial Analysis "
        "benchmarks vs. monthly quota burn. Only Pareto-optimal models are eligible: "
        "`heavy` is the value winner among frontier models within 10% of the best quality, "
        "`balanced` the value winner among models at least 60% as capable as the best, and "
        "`light` the lowest-burn frontier model; tiers may share a model. Plus the newest "
        "eligible zero-cost `free` model.",
    ]
    for tier in ordered_tiers:
        ex = explanations.get(tier) or {}
        model_id = _tier_pick_id(tier, explanations, tiers)
        lines.extend(["", f"#### `{tier}` — `{model_id}`"])
        if model_id == "None" or "monthly_allowance" not in ex:
            lines.append("- No eligible model available for this tier.")
            continue

        lines.append(
            f"- **Pricing & Allowance**: {format_allowance_value(ex.get('monthly_allowance'))} monthly allowance, "
            f"{format_cost_value(ex.get('output_cost_per_1m'))} output cost, "
            f"${ex.get('turn_cost_usd', 0.0):.4f}/turn"
            + (
                f", price multiplier `{format_multiplier(ex.get('price_multiplier'), ex.get('next_price_change'))}`"
                if ex.get("price_multiplier") is not None
                else ""
            )
            + "."
        )
        burn_str = format_burn(ex.get("quota_burn_pct"), 2)
        req_5h = format_int(ex.get("requests_per_5h"))
        req_mo = format_int(ex.get("requests_per_month"))
        basis = ex.get("burn_basis_used") or "-"
        lines.append(
            f"- **Quota Burn**: {burn_str} per 1k turns (basis: `{basis}`); "
            f"estimated requests: {req_5h} / 5h, {req_mo} / month."
        )
        if any(
            ex.get(k) is not None for k in ("aa_iq", "aa_coding", "speed_tps", "bpe", "is_pareto")
        ):
            lines.append(
                f"- **Benchmarks & Pareto**: IQ `{format_float(ex.get('aa_iq'), 1)}`, "
                f"Coding `{format_float(ex.get('aa_coding'), 1)}`, "
                f"Speed `{format_float(ex.get('speed_tps'), 1)} tok/s`, "
                f"BPE `{format_float(ex.get('bpe'), 3)}`, "
                f"Pareto frontier `{format_pareto(ex.get('is_pareto'))}`."
            )
        if ex.get("privacy") is not None:
            priv_text = format_privacy(ex.get("privacy")).rstrip(".")
            lines.append(f"- **Privacy**: {priv_text}.")
    return lines


def _published_artifacts_section(site_base: str) -> list[str]:
    """Build the single-method list of every artifact published on Pages."""
    plan_links = " | ".join(
        f"[{plan}]({_site_file(site_base, f'plans/{plan}.json')})"
        for plan in ("go", "go-plus", "go-teams")
    )
    rows = [
        [
            "Live analysis, Pareto frontier & multi-plan fallbacks",
            f"[Open page]({_site_page(site_base, 'analysis')})",
        ],
        ["Complete data index & all-models table", f"[Open page]({_site_page(site_base, 'data')})"],
        ["Consumer selection JSON", f"[select.json]({_site_file(site_base, 'select.json')})"],
        ["Ranked catalog (all models)", f"[rank.json]({_site_file(site_base, 'rank.json')})"],
        [
            "Status of every catalogue model",
            f"[models.json]({_site_file(site_base, 'models.json')})",
        ],
        ["`go` / `go-plus` / `go-teams` top-3 choices", plan_links],
        [
            "Free-tier choices across privacy/region flags",
            f"[free-matrix.json]({_site_file(site_base, 'free-matrix.json')})",
        ],
        [
            "Normalized ingest snapshot",
            f"[snapshot.json]({_site_file(site_base, 'snapshot.json')})",
        ],
        [
            "Full script output (stdout/stderr)",
            f"[full-output.txt]({_site_file(site_base, 'full-output.txt')})",
        ],
        [
            "Ingest warnings & provenance log",
            f"[fetch-log.txt]({_site_file(site_base, 'fetch-log.txt')})",
        ],
    ]
    return [
        "",
        "### Other Choices & Published Data",
        "",
        "Every artifact from this run is published on the GitHub Pages site:",
        "",
        *render_markdown_table(["Artifact", "Link"], rows),
    ]


def render_issue_markdown(
    select_payload: dict[str, Any],
    rank_models: list[dict[str, Any]] | None = None,
    *,
    script_output: str = "",
    run_url: str | None = None,
    site_url: str | None = None,
    snapshot_payload: dict[str, Any] | None = None,
    pareto_status: str | int | None = None,
) -> str:
    """Render the Actions summary and Docsify README for the Pareto-only pipeline."""
    site_base = _normalize_site_url(site_url)
    plan = select_payload.get("plan", "go")
    stamps = read_provenance(select_payload)
    snap_info = select_payload.get("snapshot") or {}
    benchmark_source = snap_info.get("benchmark_source", "none")

    lines = stale_banner(select_payload, snapshot_payload)
    lines.extend(
        [
            "## OpenCode Go Model Optimizer — Latest Tier Selections",
            "",
            f"- {render_provenance_line(stamps, code=True)}",
            f"- **Plan**: `{plan}` | **Snapshot**: `{snap_info.get('source', 'file')}` "
            f"| **Benchmarks**: `{benchmark_source}`",
        ]
    )
    if pareto_status is not None:
        status_text = str(pareto_status)
        if status_text == "0":
            pareto_label = "**SUCCEEDED**"
        elif status_text == "4":
            pareto_label = "**UNAVAILABLE** (transient Artificial Analysis failure, exit `4`)"
        else:
            pareto_label = f"**FAILED** (exit `{status_text}`)"
        lines.append(f"- **Pareto**: {pareto_label}")
    if run_url:
        lines.append(f"- **Workflow Run**: {run_url}")
    if site_base:
        lines.append(f"- **GitHub Pages**: {site_base}")
        lines.append(f"- **All data & other choices**: {_site_page(site_base, 'data')}")

    lines.extend(_format_settings_lines(select_payload))

    explanations = select_payload.get("explanations") or {}
    tiers = select_payload.get("tiers") or {}
    ordered = _ordered_tiers(explanations, tiers)
    table, saw_aa = _render_select_json_table(select_payload, include_aa=True)
    lines.extend(["", "### Tier Selections", "", *table])
    lines.extend(_render_visual_tier_summary(plan, ordered, explanations, tiers))
    lines.extend(_render_tier_explanations(ordered, explanations, tiers))

    if rank_models:
        lines.extend(
            [
                "",
                *_render_full_catalog_section(
                    "### Full Comparison Catalog (`rank`)", rank_models, command="rank"
                ),
            ]
        )

    if site_base:
        lines.extend(_published_artifacts_section(site_base))

    script_details = render_details_block("<code>optimizer</code> full output", script_output)
    if script_details:
        lines.extend(["", "### Full Script Output", "", *script_details])

    has_aa_data = benchmark_source in ("aa_live", "aa_cache") or saw_aa
    if has_aa_data:
        lines.extend(["", "---", "*Source: Artificial Analysis (artificialanalysis.ai)*"])
    return "\n".join(lines) + "\n"
