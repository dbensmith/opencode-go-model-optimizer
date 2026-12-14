"""Formatters for tier selection outputs."""

import json
from collections.abc import Callable, Iterable, Mapping
from functools import partial
from typing import Any

from opencode_go_model_optimizer.engine.criteria import SelectionCriteria
from opencode_go_model_optimizer.engine.pareto import (
    compute_burn_pct,
    compute_turn_cost,
)
from opencode_go_model_optimizer.engine.tiers import STANDARD_TIERS
from opencode_go_model_optimizer.formatters.markdown import (
    format_burn,
    format_float,
    format_multiplier,
    format_turn_cost,
    render_provenance_line,
)
from opencode_go_model_optimizer.formatters.table import (
    _model_map,
    _model_value_cells,
    _next_change,
    render_table,
)
from opencode_go_model_optimizer.ingest.models import NormalizedModel
from opencode_go_model_optimizer.numbers import json_count, json_multiplier, serialize_inf_float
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


def _collection_payload(
    plans: dict[str, dict[str, Any]],
    primary_plan: str,
    profiles: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Build the all-plan JSON envelope: primary payload at top level plus ``plans``."""
    if profiles:
        plans = {
            name: {**payload, "profiles": {p: profiles[p][name] for p in profiles}}
            for name, payload in plans.items()
        }
    primary = plans[primary_plan]
    return {
        **primary,
        "schema_version": 1,
        "plans": plans,
    }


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
    return json.dumps(_collection_payload(plans, primary_plan, profiles), indent=2)


def settings_payload(criteria: SelectionCriteria) -> dict[str, Any]:
    """Serialize the effective selection criteria for provenance in outputs."""
    return {
        "top_n": criteria.top_n,
        "profile": criteria.profile,
        "price_basis": criteria.price_basis,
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


def _model_metrics(m: NormalizedModel) -> tuple[float | None, float | None]:
    """Return (quota burn %, turn cost USD) for a model, computing burn when unpublished."""
    burn = m.composite_burn_pct if m.composite_burn_pct is not None else compute_burn_pct(m)
    return burn, compute_turn_cost(m)


def explain_tiers(
    tiers: dict[str, str],
    models: list[NormalizedModel],
    criteria: SelectionCriteria | None = None,
) -> dict[str, dict[str, Any]]:
    """Build detailed per-tier metrics and selection rationale."""
    model_map = _model_map(models)

    explanations: dict[str, dict[str, Any]] = {}
    for tier, full_id in tiers.items():
        m = model_map.get(full_id)
        if m:
            quota_burn, turn_cost = _model_metrics(m)
            explanations[tier] = {
                "model_id": full_id,
                "name": m.name,
                "monthly_allowance": serialize_inf_float(m.monthly_allowance),
                "output_cost_per_1m": m.cost.output,
                "turn_cost_usd": round(turn_cost, 6) if turn_cost is not None else None,
                "quota_burn_pct": round(quota_burn, 2) if quota_burn is not None else 0.0,
                "aa_iq": m.aa_iq,
                "aa_engineering": m.aa_engineering,
                "speed_tps": m.speed_tps,
                "bpe": round(m.bpe, 4) if m.bpe is not None else None,
                "is_pareto": m.is_pareto,
                "context": m.limit.context,
            }
            est = m.request_estimate
            explanations[tier]["requests_per_5h"] = json_count(est.per_5h) if est else None
            explanations[tier]["requests_per_month"] = json_count(est.per_month) if est else None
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


def _compact_lines(
    tiers: dict[str, str],
    names: dict[str, str] | None = None,
    *,
    plan: str | None = None,
) -> list[str]:
    """Compact lines for one plan, optionally prefixed with ``<plan> `` (empty tiers yield none)."""
    lines: list[str] = []
    for tier, model_id in tiers.items():
        if not model_id:
            continue
        name = (names or {}).get(tier, "")
        line = f"{tier} {model_id} {name}" if name else f"{tier} {model_id}"
        lines.append(f"{plan} {line}" if plan is not None else line)
    return lines


def format_select_compact(tiers: dict[str, str], names: dict[str, str] | None = None) -> str:
    """Format tier selection as compact space-delimited lines with optional display names."""
    return "\n".join(_compact_lines(tiers, names))


def format_select_all_compact(
    plans: dict[str, dict[str, str]],
    names: dict[str, dict[str, str]] | None = None,
) -> str:
    """Format every plan as ``<plan> <tier> <model_id> [name]`` compact lines."""
    lines: list[str] = []
    for plan, tiers in plans.items():
        lines.extend(_compact_lines(tiers, (names or {}).get(plan), plan=plan))
    return "\n".join(lines)


def _tier_kv_lines(
    entries: Iterable[
        tuple[str | None, dict[str, str], dict[str, list[str]] | None, dict[str, str] | None]
    ],
    line: Callable[[str | None, str, str, str], str],
) -> str:
    """Format per-entry primary, name, then fallback lines (``STANDARD_TIERS`` order)."""
    lines: list[str] = []
    for plan, tiers, fallbacks, names in entries:
        lines.extend(line(plan, tier, "", tiers.get(tier, "")) for tier in STANDARD_TIERS)
        if names is not None:
            lines.extend(line(plan, tier, "name", names.get(tier, "")) for tier in STANDARD_TIERS)
        if fallbacks is not None:
            lines.extend(
                line(plan, tier, "fallbacks", ",".join(fallbacks.get(tier, [])))
                for tier in STANDARD_TIERS
            )
    return "\n".join(lines)


def _plan_slug(plan: str) -> str:
    """Return an environment/output-safe plan identifier."""
    return "".join(char if char.isalnum() else "_" for char in plan).strip("_").upper()


def _kv_line(style: str, plan: str | None, tier: str, suffix: str, value: str) -> str:
    """Build one env/github line; a missing/empty plan slug stays unscoped (no ``__``)."""
    # A plan that slugs to "" (empty/non-alphanumeric, outside PLANS) emits unscoped keys;
    # previously this produced e.g. OPENCODE_MODEL__HEAVY (double underscore).
    slug = _plan_slug(plan) if plan else ""
    if style == "env":
        parts = ["OPENCODE_MODEL", *([slug] if slug else []), tier.upper()]
        if suffix:
            parts.append(suffix.upper())
        return f'{"_".join(parts)}="{value}"'
    parts = [slug.lower(), tier] if slug else [tier]
    if suffix:
        parts.append(suffix)
    return f"{'_'.join(parts)}={value}"


def _env_line(tier: str, suffix: str, value: str) -> str:
    return _kv_line("env", None, tier, suffix, value)


def _github_output_line(tier: str, suffix: str, value: str) -> str:
    return _kv_line("github", None, tier, suffix, value)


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
            _tier_kv_lines([(None, tiers, fallbacks, names)], partial(_kv_line, "env")),
        ]
    )


def format_select_all_env(
    plans: dict[str, dict[str, str]],
    fallbacks: dict[str, dict[str, list[str]]] | None = None,
    names: dict[str, dict[str, str]] | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format every plan as plan-scoped shell environment variable assignments."""
    entries = [
        (plan, plan_tiers, (fallbacks or {}).get(plan), (names or {}).get(plan))
        for plan, plan_tiers in plans.items()
    ]
    return "\n".join(
        [
            *_provenance_lines(provenance, _env_line),
            f'OPENCODE_MODEL_PLANS="{",".join(plans)}"',
            _tier_kv_lines(entries, partial(_kv_line, "env")),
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
            _tier_kv_lines([(None, tiers, fallbacks, names)], partial(_kv_line, "github")),
        ]
    )


def format_select_all_github_output(
    plans: dict[str, dict[str, str]],
    fallbacks: dict[str, dict[str, list[str]]] | None = None,
    names: dict[str, dict[str, str]] | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format every plan as plan-scoped GitHub Actions key=value output lines."""
    entries = [
        (plan, plan_tiers, (fallbacks or {}).get(plan), (names or {}).get(plan))
        for plan, plan_tiers in plans.items()
    ]
    return "\n".join(
        [
            *_provenance_lines(provenance, _github_output_line),
            f"plans={','.join(plans)}",
            _tier_kv_lines(entries, partial(_kv_line, "github")),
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
    m = model_map.get(full_id)
    if not m:
        return [tier, full_id or "None"]

    row = [tier, full_id, m.name or "-", *_model_value_cells(m)]
    if explain:
        burn_val, turn_cost = _model_metrics(m)
        row.extend(
            [
                format_float(m.aa_iq, 1),
                format_float(m.bpe, 3),
                format_burn(burn_val),
                format_turn_cost(turn_cost),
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


def _render_select_table(
    plans: Mapping[str, tuple[dict[str, str], list[NormalizedModel]]],
    *,
    scoped_plan: str | None,
    explain: bool,
    criteria: SelectionCriteria | None,
    provenance: dict[str, Any] | None,
) -> str:
    """Render the select table for one scoped plan or the all-plan comparison."""
    model_maps = {plan: _model_map(models) for plan, (_, models) in plans.items()}
    header = render_provenance_line(provenance if provenance is not None else make_provenance())
    show_mult = explain and _show_price_multiplier(
        [model_maps[plan] for plan in plans],
        [tiers for tiers, _ in plans.values()],
    )
    rows: list[list[str]] = []
    for plan, (tiers, _) in plans.items():
        for tier, full_id in tiers.items():
            row = _select_table_row(
                tier,
                full_id,
                model_maps[plan],
                explain=explain,
                show_mult=show_mult,
                criteria=criteria,
            )
            rows.append(row if scoped_plan is not None else [plan, *row])
    headers = _select_table_headers(plan=scoped_plan, explain=explain, show_mult=show_mult)
    return f"{header}\n{render_table(headers, rows)}"


def format_select_table(
    tiers: dict[str, str],
    models: list[NormalizedModel],
    plan: str = "go",
    explain: bool = False,
    criteria: SelectionCriteria | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format tier selection as a human-readable ASCII table."""
    return _render_select_table(
        {plan: (tiers, models)},
        scoped_plan=plan,
        explain=explain,
        criteria=criteria,
        provenance=provenance,
    )


def format_select_all_table(
    plans: dict[str, tuple[dict[str, str], list[NormalizedModel]]],
    *,
    explain: bool = False,
    criteria: SelectionCriteria | None = None,
    provenance: dict[str, Any] | None = None,
) -> str:
    """Format every plan as one ASCII table with a leading Plan column."""
    return _render_select_table(
        plans,
        scoped_plan=None,
        explain=explain,
        criteria=criteria,
        provenance=provenance,
    )
