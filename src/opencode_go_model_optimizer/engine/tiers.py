"""Pareto tier allocator mapping benchmarked models to capability tiers."""

import math
from dataclasses import dataclass

from opencode_go_model_optimizer.engine.criteria import (
    SelectionCriteria,
    catalogue_eligibility_reason,
    exclusion_reasons,
    passes_privacy,
)
from opencode_go_model_optimizer.engine.free_tier import rank_free_models, recency_key
from opencode_go_model_optimizer.engine.pareto import (
    compute_burn_pct,
    evaluate_pareto,
    filter_benchmarked_models,
    model_burn,
)
from opencode_go_model_optimizer.engine.pricing import apply_price_basis
from opencode_go_model_optimizer.ingest.models import (
    NormalizedModel,
    is_model_available,
    matches_any_id,
)

STANDARD_TIERS = ["heavy", "balanced", "light", "free"]
PAID_TIERS = ("heavy", "balanced", "light")
HEAVY_QUALITY_RATIO = 0.9
BALANCED_QUALITY_RATIO = 0.6
LIGHT_QUALITY_RATIO = 0.4


def _value(quality: float, burn: float) -> float:
    """Quality per unit of burn; zero burn with quality is perfect value."""
    if burn == 0.0 and quality > 0:
        return math.inf
    return quality / burn if burn > 0 and quality > 0 else 0.0


class BenchmarksUnavailableError(ValueError):
    """Pareto ranking has no eligible model with Artificial Analysis data.

    ``transient`` marks a rate limit/cooldown, 5xx, or network failure so the CLI can
    report it neutrally (exit 4) instead of treating it as a real failure (exit 1).
    """

    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


def _apply_filters(models: list[NormalizedModel], c: SelectionCriteria) -> list[NormalizedModel]:
    """Apply privacy/region, context, output, output-cost, and quota-burn constraints."""
    skips = c.skip_models
    min_ctx = c.min_context
    min_out = c.min_output
    max_cost = c.max_output_cost
    max_burn = c.max_burn
    prof, mix, basis = c.profile, c.token_mix, c.burn_basis

    return [
        m
        for m in models
        if catalogue_eligibility_reason(m, plan=c.plan) is None
        and (not skips or not matches_any_id(m, skips))
        and passes_privacy(m, c)
        and (min_ctx <= 0 or m.limit.context >= min_ctx)
        and (min_out <= 0 or m.limit.output >= min_out)
        and (max_cost is None or m.is_zero_cost or m.cost.output <= max_cost)
        and (max_burn is None or compute_burn_pct(m, prof, mix, basis) <= max_burn)
    ]


def _excluded_models(
    models: list[NormalizedModel], c: SelectionCriteria
) -> list[dict[str, object]]:
    """Describe models that cannot occupy any tier under the effective criteria."""
    excluded: list[dict[str, object]] = []
    for m in sorted(models, key=lambda model: model.id):
        reasons = exclusion_reasons(m, c)
        if reasons:
            excluded.append({"model_id": m.full_id, "reasons": reasons})
    return excluded


@dataclass(frozen=True)
class TierSelection:
    """Primary picks and ordered candidates from the filtered, evaluated model pool."""

    primary: dict[str, str]
    candidates: dict[str, list[str]]
    models: list[NormalizedModel]
    tier_rankings: dict[str, list[NormalizedModel]]
    excluded: list[dict[str, object]]


def _is_unused(m: NormalizedModel, used: set[str]) -> bool:
    return not matches_any_id(m, used)


def _claim(selected: dict[str, str], used: set[str], tier: str, m: NormalizedModel) -> None:
    selected[tier] = m.full_id
    used.add(m.id)
    used.add(m.full_id)


def _pick_unused(ranked: list[NormalizedModel], used: set[str]) -> NormalizedModel | None:
    """First unused model, or the top one when every candidate is already claimed."""
    return next((m for m in ranked if _is_unused(m, used)), ranked[0] if ranked else None)


def _seed_selection(
    models: list[NormalizedModel],
    preferred: dict[str, str],
    free_ranked: list[NormalizedModel],
    plan: str,
) -> tuple[dict[str, str], set[str]]:
    """Apply pinned preferences, then pick the free tier."""
    selected: dict[str, str] = {}
    used: set[str] = set()
    for tier in STANDARD_TIERS:
        pref = preferred.get(tier)
        if pref:
            hit = next(
                (
                    m
                    for m in models
                    if pref in (m.full_id, m.id)
                    and catalogue_eligibility_reason(m, plan=plan) is None
                ),
                None,
            )
            if hit:
                _claim(selected, used, tier, hit)
    if "free" not in selected:
        free_pick = _pick_unused(free_ranked, used)
        if free_pick:
            _claim(selected, used, "free", free_pick)
    return selected, used


def _tie_tail(m: NormalizedModel, *, include_speed: bool = False) -> tuple[object, ...]:
    """Return optional negative speed followed by the deterministic recency key."""
    if include_speed:
        return (-(m.speed_tps or 0.0), recency_key(m))
    return (recency_key(m),)


def _pareto_rank_key(
    m: NormalizedModel,
    *,
    include_speed: bool = False,
) -> tuple[object, ...]:
    """Sort key for Pareto-evaluated models: BPE desc, quality desc, burn asc."""
    return (
        -(m.bpe or 0.0),
        -(m.effective_quality or 0.0),
        model_burn(m),
        *_tie_tail(m, include_speed=include_speed),
    )


def _pick_paid_tiers(
    selected: dict[str, str], used: set[str], tier_rankings: dict[str, list[NormalizedModel]]
) -> None:
    for tier in PAID_TIERS:
        if tier not in selected and tier_rankings[tier]:
            _claim(selected, used, tier, tier_rankings[tier][0])


def _rank_paid_tiers(
    evaluated: list[NormalizedModel], c: SelectionCriteria
) -> dict[str, list[NormalizedModel]]:
    """Rank the Pareto frontier for each paid tier's objective."""
    benchmarked = filter_benchmarked_models(evaluated, c.skip_models)
    if not benchmarked:
        raise BenchmarksUnavailableError(
            "Pareto ranking requires Artificial Analysis benchmarks, but no eligible "
            "models have benchmark data; AA data is missing or failed"
        )

    def quality(m: NormalizedModel) -> float:
        return m.effective_quality or 0.0

    def value_key(m: NormalizedModel, *, include_speed: bool) -> tuple[object, ...]:
        q = quality(m)
        burn = model_burn(m)
        value = _value(q, burn)
        return (
            not bool(m.is_pareto),
            -value,
            -q,
            burn,
            -(m.bpe or 0.0),
            *_tie_tail(m, include_speed=include_speed),
        )

    def light_key(m: NormalizedModel) -> tuple[object, ...]:
        return (
            not bool(m.is_pareto),
            model_burn(m),
            -quality(m),
            -(m.bpe or 0.0),
            *_tie_tail(m, include_speed=True),
        )

    frontier = [m for m in benchmarked if m.is_pareto] or benchmarked
    best_quality = max((quality(m) for m in frontier), default=0.0)
    heavy_pool = [
        m for m in frontier if quality(m) >= best_quality * HEAVY_QUALITY_RATIO
    ] or frontier
    balanced_pool = [
        m for m in frontier if quality(m) >= best_quality * BALANCED_QUALITY_RATIO
    ] or frontier
    # A zero-burn model is always the lowest-burn frontier member, so light needs a
    # quality floor or a much weaker free model would win it over a capable paid one.
    light_pool = [
        m for m in frontier if quality(m) >= best_quality * LIGHT_QUALITY_RATIO
    ] or frontier
    return {
        "heavy": sorted(heavy_pool, key=lambda m: value_key(m, include_speed=True)),
        "balanced": sorted(balanced_pool, key=lambda m: value_key(m, include_speed=False)),
        "light": sorted(light_pool, key=light_key),
    }


def _evaluate(models: list[NormalizedModel], c: SelectionCriteria) -> list[NormalizedModel]:
    return evaluate_pareto(
        models,
        profile=c.profile,
        skip_models=c.skip_models,
        token_mix=c.token_mix,
        weights=c.weights,
        burn_basis=c.burn_basis,
    )


def _diversify_free_tier(selected: dict[str, str], free_ranked: list[NormalizedModel]) -> None:
    """Give the free tier the runner-up when a paid tier already claimed its pick."""
    paid_picks = {selected[tier] for tier in PAID_TIERS if selected.get(tier)}
    if selected.get("free") and selected["free"] in paid_picks:
        runner_up = next((m for m in free_ranked if m.full_id not in paid_picks), None)
        if runner_up is not None:
            selected["free"] = runner_up.full_id


def _allocate_tiers(
    models: list[NormalizedModel], c: SelectionCriteria, evaluated: list[NormalizedModel]
) -> tuple[dict[str, str], dict[str, list[NormalizedModel]], list[NormalizedModel]]:
    """Allocate tiers from one evaluated pool; paid tiers may share a model."""
    free_ranked = rank_free_models(evaluated, skip_models=c.skip_models, plan=c.plan)
    tier_rankings = _rank_paid_tiers(evaluated, c)
    selected, used = _seed_selection(models, c.preferred_tiers, free_ranked, c.plan)
    _pick_paid_tiers(selected, used, tier_rankings)
    if "free" not in c.preferred_tiers:
        _diversify_free_tier(selected, free_ranked)
    for tier in STANDARD_TIERS:
        selected.setdefault(tier, "")
    return selected, tier_rankings, free_ranked


def _prepare_models(
    models: list[NormalizedModel], c: SelectionCriteria, *, available_only: bool = False
) -> list[NormalizedModel]:
    """Apply price basis and selection filters, optionally restricting to available models."""
    filtered = _apply_filters(apply_price_basis(models, c.price_basis, c.at), c)
    return [m for m in filtered if is_model_available(m)] if available_only else filtered


def select_tiers(models: list[NormalizedModel], c: SelectionCriteria) -> TierSelection:
    """Pick one model per tier plus up to ``c.top_n`` ordered candidates."""
    filtered = _prepare_models(models, c)
    evaluated = _evaluate(filtered, c)
    selected, tier_rankings, free_ranked = _allocate_tiers(filtered, c, evaluated)
    primary = {tier: selected.get(tier, "") for tier in STANDARD_TIERS}
    selected_ids = set(primary.values())
    excluded = [
        item for item in _excluded_models(models, c) if item["model_id"] not in selected_ids
    ]

    if c.top_n <= 1:
        return TierSelection(
            primary,
            {tier: ([primary[tier]] if primary[tier] else []) for tier in STANDARD_TIERS},
            evaluated,
            tier_rankings,
            excluded,
        )

    frontier = [m for m in evaluated if m.is_pareto]
    general_paid = sorted(frontier, key=lambda m: _pareto_rank_key(m, include_speed=True))

    def fill(tier: str, pools: list[list[NormalizedModel]]) -> list[str]:
        candidates = [primary[tier]] if primary[tier] else []
        for ranked in pools:
            for m in ranked:
                if len(candidates) >= c.top_n:
                    break
                if m.full_id not in candidates:
                    candidates.append(m.full_id)
        return candidates

    candidates = {"free": fill("free", [free_ranked])}
    for tier in PAID_TIERS:
        candidates[tier] = fill(tier, [tier_rankings[tier], general_paid])
    return TierSelection(
        primary,
        {tier: candidates[tier] for tier in STANDARD_TIERS},
        evaluated,
        tier_rankings,
        excluded,
    )


def rank_catalog(models: list[NormalizedModel], c: SelectionCriteria) -> list[NormalizedModel]:
    """Rank available models by Pareto metrics and annotate tier assignments."""
    available_models = _prepare_models(models, c, available_only=True)
    evaluated = _evaluate(available_models, c)
    ranked = sorted(evaluated, key=lambda m: _pareto_rank_key(m))
    tiers_map, _, _ = _allocate_tiers(available_models, c, evaluated)
    tier_by_full_id: dict[str, str] = {}
    for tier_name, full_id in tiers_map.items():
        if full_id and full_id not in tier_by_full_id:
            tier_by_full_id[full_id] = tier_name

    return [
        m.model_copy(
            update={
                "rank": idx,
                "tier": tier_by_full_id.get(m.full_id),
                "effective_quality": m.effective_quality,
            }
        )
        for idx, m in enumerate(ranked, start=1)
    ]
