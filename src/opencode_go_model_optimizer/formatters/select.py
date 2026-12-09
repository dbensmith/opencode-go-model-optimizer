"""Formatters for tier selection outputs."""

import json
from collections.abc import Callable
from typing import Any

from opencode_go_model_optimizer.engine.criteria import SelectionCriteria
from opencode_go_model_optimizer.engine.pareto import (
    compute_burn_pct,
    compute_turn_cost,
    resolve_burn_basis,
)
from opencode_go_model_optimizer.engine.tiers import STANDARD_TIERS
from opencode_go_model_optimizer.formatters.markdown import (
    format_multiplier,
    render_provenance_line,
)
from opencode_go_model_optimizer.formatters.table import (
    _burn_basis,
    _model_map,
    _model_value_cells,
    _next_change,
    render_table,
)
from opencode_go_model_optimizer.ingest.models import NormalizedModel
from opencode_go_model_optimizer.numbers import json_allowance, json_count, json_multiplier
from opencode_go_model_optimizer.timestamps import format_timestamp
from opencode_go_model_optimizer.timestamps import provenance as make_provenance


def select_json_payload(
    tiers: dict[str, str],
    plan: str = "go",
    provenance: dict[str, Any] | None = None,
    explanations: dict[str, dict[str, Any]] | None = None,
    fallbacks: dict[str, list[str]] | None = None,
    *,
    names: dict[str, str],
    snapshot_info: dict[str, Any],
    settings: dict[str, Any],
    excluded: list[dict[str, object]] | None = None,
) -> dict[str, Any]:
    """Build one plan's select JSON payload with required provenance blocks."""
    payload: dict[str, Any] = {
        "plan": plan,
        "tiers": tiers,
        "names": {tier: names[tier] for tier in tiers},
        "snapshot": snapshot_info,
        "settings": settings,
    }
    payload.update(provenance if provenance is not None else make_provenance())
    if fallbacks is not None:
        payload["fallbacks"] = fallbacks
    if explanations is not None:
        payload["explanations"] = explanations
    if excluded is not None:
        payload["excluded"] = excluded
    return payload


def format_select_json(
    tiers: dict[str, str],
    plan: str = "go",
    provenance: dict[str, Any] | None = None,
    explanations: dict[str, dict[str, Any]] | None = None,
    fallbacks: dict[str, list[str]] | None = None,
    *,
    names: dict[str, str],
    snapshot_info: dict[str, Any],
    settings: dict[str, Any],
    excluded: list[dict[str, object]] | None = None,
) -> str:
    """Format tier selection as JSON with required names/snapshot/settings blocks."""
    payload = select_json_payload(
        tiers,
        plan=plan,
        provenance=provenance,
        explanations=explanations,
        fallbacks=fallbacks,
        names=names,
        snapshot_info=snapshot_info,
        settings=settings,
        excluded=excluded,
    )
    return json.dumps(payload, indent=2)


def format_select_all_json(
    plans: dict[str, dict[str, Any]],
    *,
    primary_plan: str,
    profiles: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> str:
    """Format every plan as one versioned collection keyed by plan ID.

    The primary plan's fields stay at the top level for compatibility with the
    original single-plan payload. Consumers that understand ``plans`` should
    read only that map; its entries have the same schema as ``select --plan``.

    When ``profiles`` is given (profile -> plan -> payload), each plan entry
    gains a ``profiles`` map of that plan's payload under every workload
    profile, with the plan entry itself remaining the primary profile's
    payload for backward compatibility.
    """
    if profiles:
        plans = {
            name: {**payload, "profiles": {p: profiles[p][name] for p in profiles}}
            for name, payload in plans.items()
        }
    primary = plans[primary_plan]
    payload = {
        **primary,
        "schema_version": 1,
        "plans": plans,
    }
    return json.dumps(payload, indent=2)


def settings_payload(criteria: SelectionCriteria) -> dict[str, Any]:
    """Serialize the effective selection criteria for provenance in outputs."""
    return {
        "top_n": criteria.top_n,
        "profile": criteria.profile,
        "price_basis": criteria.price_basis,
        "burn_basis": criteria.burn_basis,
        "allow_global_region": criteria.allow_global_region,
        "allow_paid_training": criteria.allow_paid_training,
        "allow_free_training": criteria.allow_free_training,
        "max_retention_days": criteria.max_retention_days,
        "require_zdr": criteria.require_zdr,
        "min_context": criteria.min_context,
        "min_output": criteria.min_output,
        "max_output_cost": criteria.max_output_cost,
        "max_burn": criteria.max_burn,
        "skip": sorted(criteria.skip_models),
        "prefer": dict(sorted(criteria.preferred_tiers.items())),
        "tokens": list(criteria.token_mix) if criteria.token_mix else None,
        "weights": list(criteria.weights) if criteria.weights else None,
        "at": format_timestamp(criteria.at) if criteria.at else None,
    }


def tier_display_names(tiers: dict[str, str], models: list[NormalizedModel]) -> dict[str, str]:
    """Display name of each tier's selected model (empty string when unknown or unnamed)."""
    model_map = _model_map(models)
    names: dict[str, str] = {}
    for tier, full_id in tiers.items():
        m = model_map.get(full_id) if full_id else None
        names[tier] = m.name if m is not None else ""
    return names


def explain_tiers(
    tiers: dict[str, str],
    models: list[NormalizedModel],
    criteria: SelectionCriteria | None = None,
) -> dict[str, dict[str, Any]]:
    """Build detailed per-tier metrics and selection rationale."""
    profile, token_mix, basis = _burn_basis(criteria)
    model_map = _model_map(models)

    explanations: dict[str, dict[str, Any]] = {}
    for tier, full_id in tiers.items():
        m = model_map.get(full_id)
        if m:
            quota_burn = (
                m.composite_burn_pct
                if m.composite_burn_pct is not None
                else compute_burn_pct(m, profile, token_mix, basis)
            )
            explanations[tier] = {
                "model_id": full_id,
                "name": m.name,
                "monthly_allowance": json_allowance(m.monthly_allowance),
                "output_cost_per_1m": m.cost.output,
                "turn_cost_usd": round(
                    compute_turn_cost(m, profile=profile, token_mix=token_mix), 6
                ),
                "quota_burn_pct": round(quota_burn, 2) if quota_burn is not None else 0.0,
                "aa_iq": m.aa_iq,
                "aa_coding": m.aa_coding,
                "speed_tps": m.speed_tps,
                "bpe": round(m.bpe, 4) if m.bpe is not None else None,
                "is_pareto": m.is_pareto,
                "context": m.limit.context,
            }
            est = m.request_estimate
            explanations[tier]["requests_per_5h"] = json_count(est.per_5h) if est else None
            explanations[tier]["requests_per_month"] = json_count(est.per_month) if est else None
            used = resolve_burn_basis(basis, profile, token_mix)
            if used == "estimate" and (est is None or est.per_month <= 0):
                used = "tokens"
            explanations[tier]["burn_basis_used"] = used
            if m.privacy is not None:
                explanations[tier]["privacy"] = m.privacy.model_dump(mode="json")
            if m.price_multiplier is not None:
                explanations[tier]["price_multiplier"] = json_multiplier(m.price_multiplier)
                change = _next_change(m, criteria)
                if change:
                    explanations[tier]["next_price_change"] = change
        else:
            explanations[tier] = {
                "model_id": full_id or "None",
                "name": "",
            }
    return explanations


def format_select_compact(tiers: dict[str, str], names: dict[str, str] | None = None) -> str:
    """Format tier selection as compact space-delimited lines with optional display names."""
    lines: list[str] = []
    for tier, model_id in tiers.items():
        if not model_id:
            continue
        name = (names or {}).get(tier, "")
        lines.append(f"{tier} {model_id} {name}" if name else f"{tier} {model_id}")
    return "\n".join(lines)


def format_select_all_compact(
    plans: dict[str, dict[str, str]],
    names: dict[str, dict[str, str]] | None = None,
) -> str:
    """Format every plan as ``<plan> <tier> <model_id> [name]`` compact lines."""
    lines: list[str] = []
    for plan, tiers in plans.items():
        plan_names = (names or {}).get(plan)
        lines.extend(
            f"{plan} {line}" for line in format_select_compact(tiers, plan_names).splitlines()
        )
    return "\n".join(lines)


def _format_tier_lines(
    tiers: dict[str, str],
    fallbacks: dict[str, list[str]] | None,
    names: dict[str, str] | None,
    format_entry: Callable[[str, str, str], str],
) -> str:
    """Format per-tier primary, display name, and fallback lines using a line formatter."""
    lines = [format_entry(tier, "", tiers.get(tier, "")) for tier in STANDARD_TIERS]
    if names is not None:
        lines.extend(format_entry(tier, "name", names.get(tier, "")) for tier in STANDARD_TIERS)
    if fallbacks is not None:
        lines.extend(
            format_entry(tier, "fallbacks", ",".join(fallbacks.get(tier, [])))
            for tier in STANDARD_TIERS
        )
    return "\n".join(lines)


def _format_all_plan_tier_lines(
    plans: dict[str, dict[str, str]],
    fallbacks: dict[str, dict[str, list[str]]] | None,
    names: dict[str, dict[str, str]] | None,
    format_entry: Callable[[str, str, str, str], str],
) -> str:
    """Format every plan's tiers with a caller-supplied plan-aware line formatter."""
    lines: list[str] = []
    for plan, tiers in plans.items():
        plan_fallbacks = (fallbacks or {}).get(plan)
        plan_names = (names or {}).get(plan)
        lines.extend(format_entry(plan, tier, "", tiers.get(tier, "")) for tier in STANDARD_TIERS)
        if plan_names is not None:
            lines.extend(
                format_entry(plan, tier, "name", plan_names.get(tier, ""))
                for tier in STANDARD_TIERS
            )
        if plan_fallbacks is not None:
            lines.extend(
                format_entry(plan, tier, "fallbacks", ",".join(plan_fallbacks.get(tier, [])))
                for tier in STANDARD_TIERS
            )
    return "\n".join(lines)


def _env_line(tier: str, suffix: str, value: str) -> str:
    key = f"OPENCODE_MODEL_{tier.upper()}"
    if suffix:
        key = f"{key}_{suffix.upper()}"
    return f'{key}="{value}"'


def _plan_slug(plan: str) -> str:
    """Return an environment/output-safe plan identifier."""
    return "".join(char if char.isalnum() else "_" for char in plan).strip("_").upper()


def _env_plan_line(plan: str, tier: str, suffix: str, value: str) -> str:
    key = f"OPENCODE_MODEL_{_plan_slug(plan)}_{tier.upper()}"
    if suffix:
        key = f"{key}_{suffix.upper()}"
    return f'{key}="{value}"'


def _github_output_line(tier: str, suffix: str, value: str) -> str:
    key = f"{tier}_{suffix}" if suffix else tier
    return f"{key}={value}"


def _github_plan_line(plan: str, tier: str, suffix: str, value: str) -> str:
    key = f"{_plan_slug(plan).lower()}_{tier}"
    if suffix:
        key = f"{key}_{suffix}"
    return f"{key}={value}"


def _provenance_lines(
    provenance: dict[str, Any] | None,
    line: Callable[[str, str, str], str],
) -> list[str]:
    """Format the three published timestamps with a caller-supplied line formatter."""
    p = provenance if provenance is not None else make_provenance()
    return [
        line("generated", "at", str(p.get("generated_at") or "")),
        line("opencode", "fetched_at", str(p.get("opencode_fetched_at") or "")),
        line("intelligence", "fetched_at", str(p.get("intelligence_fetched_at") or "")),
    ]


def format_select_env(
    tiers: dict[str, str],
    fallbacks: dict[str, list[str]] | None = None,
    names: dict[str, str] | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format tier selection as shell environment variable assignments."""
    return "\n".join(
        [
            *_provenance_lines(provenance, _env_line),
            _format_tier_lines(tiers, fallbacks, names, _env_line),
        ]
    )


def format_select_all_env(
    plans: dict[str, dict[str, str]],
    fallbacks: dict[str, dict[str, list[str]]] | None = None,
    names: dict[str, dict[str, str]] | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format every plan as plan-scoped shell environment variable assignments."""
    return "\n".join(
        [
            *_provenance_lines(provenance, _env_line),
            f'OPENCODE_MODEL_PLANS="{",".join(plans)}"',
            _format_all_plan_tier_lines(plans, fallbacks, names, _env_plan_line),
        ]
    )


def format_select_github_output(
    tiers: dict[str, str],
    fallbacks: dict[str, list[str]] | None = None,
    names: dict[str, str] | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format tier selection as GitHub Actions key=value output lines."""
    return "\n".join(
        [
            *_provenance_lines(provenance, _github_output_line),
            _format_tier_lines(tiers, fallbacks, names, _github_output_line),
        ]
    )


def format_select_all_github_output(
    plans: dict[str, dict[str, str]],
    fallbacks: dict[str, dict[str, list[str]]] | None = None,
    names: dict[str, dict[str, str]] | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format every plan as plan-scoped GitHub Actions key=value output lines."""
    return "\n".join(
        [
            *_provenance_lines(provenance, _github_output_line),
            f"plans={','.join(plans)}",
            _format_all_plan_tier_lines(plans, fallbacks, names, _github_plan_line),
        ]
    )


def _select_table_headers(*, plan: str | None, explain: bool, show_mult: bool) -> list[str]:
    """Build select table headers for a single plan or the all-plan comparison."""
    headers = ["Plan"] if plan is None else []
    headers.extend(
        [
            "Tier",
            "Model ID",
            "Model Name",
            "Allowance" if plan is None else f"Allowance ({plan})",
            "Output Cost",
            "Context",
        ]
    )
    if explain:
        headers.extend(["IQ", "BPE", "Burn %", "Turn Cost"])
        if show_mult:
            headers.append("Price x")
    return headers


def _select_table_row(
    tier: str,
    full_id: str,
    model_map: dict[str, NormalizedModel],
    *,
    explain: bool,
    show_mult: bool,
    criteria: SelectionCriteria | None,
) -> list[str]:
    """Build one select table row; render_table pads any missing explain columns."""
    profile, token_mix, basis = _burn_basis(criteria)
    m = model_map.get(full_id)
    if not m:
        return [tier, full_id or "None"]

    row = [tier, full_id, m.name or "-", *_model_value_cells(m)]
    if explain:
        burn_val = (
            m.composite_burn_pct
            if m.composite_burn_pct is not None
            else compute_burn_pct(m, profile, token_mix, basis)
        )
        turn_cost = compute_turn_cost(m, profile=profile, token_mix=token_mix)
        row.extend(
            [
                f"{m.aa_iq:.1f}" if m.aa_iq is not None else "-",
                f"{m.bpe:.3f}" if m.bpe is not None else "-",
                f"{burn_val:.1f}%" if burn_val is not None else "-",
                f"${turn_cost:.4f}",
            ]
        )
        if show_mult:
            row.append(format_multiplier(m.price_multiplier, _next_change(m, criteria)))
    return row


def _show_price_multiplier(
    model_maps: list[dict[str, NormalizedModel]],
    tiers: list[dict[str, str]],
) -> bool:
    return any(
        (m := model_map.get(fid)) is not None and m.price_multiplier is not None
        for model_map, tier_map in zip(model_maps, tiers, strict=True)
        for fid in tier_map.values()
    )


def format_select_table(
    tiers: dict[str, str],
    models: list[NormalizedModel],
    plan: str = "go",
    explain: bool = False,
    criteria: SelectionCriteria | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format tier selection as a human-readable ASCII table."""
    model_map = _model_map(models)
    header = render_provenance_line(provenance if provenance is not None else make_provenance())
    show_mult = explain and _show_price_multiplier([model_map], [tiers])
    rows = [
        _select_table_row(
            tier,
            full_id,
            model_map,
            explain=explain,
            show_mult=show_mult,
            criteria=criteria,
        )
        for tier, full_id in tiers.items()
    ]
    return (
        f"{header}\n"
        f"{render_table(_select_table_headers(plan=plan, explain=explain, show_mult=show_mult), rows)}"
    )


def format_select_all_table(
    plans: dict[str, tuple[dict[str, str], list[NormalizedModel]]],
    *,
    explain: bool = False,
    criteria: SelectionCriteria | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format every plan as one ASCII table with a leading Plan column."""
    model_maps = {plan: _model_map(models) for plan, (_, models) in plans.items()}
    header = render_provenance_line(provenance if provenance is not None else make_provenance())
    show_mult = explain and _show_price_multiplier(
        [model_maps[plan] for plan in plans],
        [tiers for tiers, _ in plans.values()],
    )
    rows: list[list[str]] = []
    for plan, (tiers, _) in plans.items():
        rows.extend(
            [
                plan,
                *_select_table_row(
                    tier,
                    full_id,
                    model_maps[plan],
                    explain=explain,
                    show_mult=show_mult,
                    criteria=criteria,
                ),
            ]
            for tier, full_id in tiers.items()
        )
    headers = _select_table_headers(plan=None, explain=explain, show_mult=show_mult)
    return f"{header}\n{render_table(headers, rows)}"
