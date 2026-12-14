"""Artificial Analysis quality and quota-burn Pareto efficiency engine."""

import bisect
import math
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from opencode_go_model_optimizer.engine.criteria import has_benchmark_data
from opencode_go_model_optimizer.ingest.models import (
    NormalizedModel,
    is_model_available,
    matches_any_id,
)


@dataclass(frozen=True)
class WorkloadProfile:
    """AA category and speed-scaling parameters for a workload profile."""

    aa_category: str = "intelligence"
    speed_scaled: bool = False


PROFILE_SPECS: dict[str, WorkloadProfile] = {
    "general": WorkloadProfile(aa_category="intelligence"),
    "engineering": WorkloadProfile(aa_category="engineering"),
    "fast": WorkloadProfile(aa_category="intelligence", speed_scaled=True),
}


def model_burn(m: NormalizedModel) -> float:
    """Return the model's composite burn percentage, defaulting to infinity when unset."""
    return m.composite_burn_pct if m.composite_burn_pct is not None else float("inf")


def quality_or_zero(m: NormalizedModel) -> float:
    """Return the model's effective quality, defaulting to 0.0 when unset."""
    return m.effective_quality or 0.0


def bpe_or_zero(m: NormalizedModel) -> float:
    """Return the model's BPE, defaulting to 0.0 when unset."""
    return m.bpe or 0.0


def compute_turn_cost(m: NormalizedModel) -> float | None:
    """USD cost of one console-profile request: allowance / estimated requests.

    ``None`` when the model has no published request estimate; zero-cost
    (unlimited) models cost nothing.
    """
    if m.is_zero_cost:
        return 0.0
    est = m.request_estimate
    allowance = m.monthly_allowance
    if est is None or allowance is None or not math.isfinite(allowance):
        return None
    if math.isinf(est.per_month):
        return 0.0
    if est.per_month <= 0:
        return None
    return allowance / est.per_month


def compute_burn_pct(m: NormalizedModel) -> float:
    """Monthly quota burn % per 1,000 requests from the console estimate.

    ``1000 / requests_per_month * 100`` scaled by the effective price
    multiplier. Zero-cost (unlimited) models burn nothing; a model with no
    published estimate cannot be ranked (infinite burn).
    """
    if m.is_zero_cost:
        return 0.0
    est = m.request_estimate
    if est is None or est.per_month <= 0:
        return math.inf
    if math.isinf(est.per_month):
        return 0.0
    mult = 1.0 if m.price_multiplier is None else m.price_multiplier
    return 1000.0 / est.per_month * 100.0 * mult


def _aa_category_score(m: NormalizedModel, category: str) -> float | None:
    """Return a model's score for an AA category, when published."""
    if category == "intelligence":
        return m.aa_iq
    if category == "engineering":
        return m.aa_engineering
    return m.aa_categories.get(category)


def _fallback_score(m: NormalizedModel) -> float:
    """First available AA score: intelligence, engineering, then any category."""
    for value in (
        m.aa_iq,
        m.aa_engineering,
        *(m.aa_categories[k] for k in sorted(m.aa_categories)),
    ):
        if value is not None:
            return float(value)
    return 0.0


def effective_quality(
    m: NormalizedModel,
    profile: str = "general",
    weights: tuple[float, float] | None = None,
) -> float:
    """Compute effective quality from the profile's AA category rating.

    ``general`` and ``fast`` use the Intelligence Index, ``engineering`` uses
    the Engineering Index; a missing category falls back to any published AA
    score. Explicit ``weights`` keep the legacy intelligence/coding blend.
    ``fast`` additionally scales quality by output speed.
    """
    spec = PROFILE_SPECS[profile]
    if weights is not None:
        iq_weight, coding_weight = weights
        if m.aa_iq is not None and m.aa_engineering is not None:
            base_q = iq_weight * m.aa_iq + coding_weight * m.aa_engineering
        else:
            base_q = _fallback_score(m)
    else:
        scored = _aa_category_score(m, spec.aa_category)
        base_q = float(scored) if scored is not None else _fallback_score(m)

    if spec.speed_scaled and base_q > 0 and m.speed_tps is not None and m.speed_tps > 0:
        return base_q * (0.85 + 0.15 * min(2.0, m.speed_tps / 100.0))
    return base_q


def filter_benchmarked_models(
    models: Sequence[NormalizedModel],
    skip_models: AbstractSet[str] = frozenset(),
) -> list[NormalizedModel]:
    """Return available, benchmarked models not in ``skip_models``.

    Zero-cost (free) models are included: their AA results are real quality data, and
    with zero burn they can legitimately win any tier.
    """
    return [
        m
        for m in models
        if is_model_available(m) and has_benchmark_data(m) and not matches_any_id(m, skip_models)
    ]


def evaluate_pareto(
    models: list[NormalizedModel],
    profile: str = "general",
    skip_models: AbstractSet[str] | None = None,
    weights: tuple[float, float] | None = None,
) -> list[NormalizedModel]:
    """Return copies of the models with Quota Burn and Bidirectional Pareto Efficiency (BPE) set.

    The input models are never mutated.
    """
    skips = skip_models or frozenset()

    # 1. Copy, clear stale metrics and compute burn for each model
    models = [m.model_copy() for m in models]
    for m in models:
        m.bpe = None
        m.is_pareto = None
        m.effective_quality = effective_quality(m, profile=profile, weights=weights)
        m.composite_burn_pct = compute_burn_pct(m)

    # Models with benchmark intelligence (zero-cost models included), minus skips
    benchmarked = filter_benchmarked_models(models, skips)
    if not benchmarked:
        return models

    # 2. Compute BPE over benchmarked pool
    qb_list = [(m.effective_quality or 0.0, m.composite_burn_pct or 0.0) for m in benchmarked]

    # Precompute min_burn_at_q using single-pass min_burn_by_q
    min_burn_by_q: dict[float, float] = {}
    for q, b in qb_list:
        if not math.isnan(b):
            curr = min_burn_by_q.get(q)
            if curr is None or b < curr:
                min_burn_by_q[q] = b
        elif q not in min_burn_by_q:
            min_burn_by_q[q] = float("inf")

    q_to_min_burn: dict[float, float] = {}
    running_min_burn = float("inf")
    for uq in sorted(min_burn_by_q, reverse=True):
        running_min_burn = min(running_min_burn, min_burn_by_q[uq])
        q_to_min_burn[uq] = running_min_burn

    # Precompute max_q_at_burn using models sorted by burn ascending
    sorted_by_burn = sorted(
        [item for item in qb_list if not math.isnan(item[1])],
        key=lambda x: x[1],
    )
    burns_sorted = [x[1] for x in sorted_by_burn]
    prefix_max_q: list[float] = []
    curr_max_q = -float("inf")
    for q_val, _ in sorted_by_burn:
        curr_max_q = max(curr_max_q, q_val)
        prefix_max_q.append(curr_max_q)

    for idx, m in enumerate(benchmarked):
        q, burn = qb_list[idx]

        # Factor 1: Burn Efficiency against peers with Quality >= q
        min_burn_at_q = q_to_min_burn.get(q, burn)
        if math.isinf(burn) or math.isnan(burn) or burn <= 0.0:
            burn_eff = 1.0 if burn == 0.0 else 0.0
        else:
            burn_eff = min(1.0, min_burn_at_q / burn)

        # Factor 2: Quality Efficiency against peers with burn <= burn
        if math.isnan(burn) or not burns_sorted:
            max_q_at_burn = q
        else:
            idx_b = bisect.bisect_right(burns_sorted, burn + 1e-9)
            max_q_at_burn = prefix_max_q[idx_b - 1] if idx_b > 0 else q

        qual_eff = min(1.0, (q / max_q_at_burn) ** 2) if max_q_at_burn > 0 else 1.0

        if math.isnan(burn_eff):
            burn_eff = 0.0
        if math.isnan(qual_eff):
            qual_eff = 0.0

        bpe = burn_eff * qual_eff
        is_pareto = (burn <= min_burn_at_q + 1e-9) and (q >= max_q_at_burn - 1e-9)

        m.bpe = bpe
        m.is_pareto = is_pareto

    return models
