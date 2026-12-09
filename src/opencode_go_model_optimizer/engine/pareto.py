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

# Uniform agentic turn token mix: 750 in / 60,000 cached read / 250 out
STD_IN = 750
STD_CACHE = 60000
STD_OUT = 250


@dataclass(frozen=True)
class WorkloadProfile:
    """Fallback token mix and Artificial Analysis category for a workload profile.

    Burn normally comes from the console's per-model request estimates
    (``estimate`` basis), so the token mix only matters when an estimate is
    missing or ``--tokens``/``--burn-basis tokens`` is requested. Quality is
    the profile's AA category rating (see ``effective_quality``).
    """

    token_mix: tuple[int, int, int]
    aa_category: str = "intelligence"
    speed_scaled: bool = False


PROFILE_SPECS: dict[str, WorkloadProfile] = {
    "general": WorkloadProfile(
        token_mix=(STD_IN, STD_CACHE, STD_OUT),
        aa_category="intelligence",
    ),
    "engineering": WorkloadProfile(
        token_mix=(1500, 100000, 800),
        aa_category="engineering",
    ),
    "fast": WorkloadProfile(
        token_mix=(500, 20000, 150),
        aa_category="intelligence",
        speed_scaled=True,
    ),
}


def model_burn(m: NormalizedModel) -> float:
    """Return the model's composite burn percentage, defaulting to infinity when unset."""
    return m.composite_burn_pct if m.composite_burn_pct is not None else float("inf")


def compute_turn_cost(
    m: NormalizedModel,
    profile: str = "general",
    token_mix: tuple[int, int, int] | None = None,
) -> float:
    """Compute the cost in USD of a standardized agentic turn for a given profile."""
    if m.is_zero_cost:
        return 0.0
    if any(p is None for p in (m.cost.input, m.cost.cache_read, m.cost.output)):
        return math.inf  # unpublished prices cannot be ranked
    spec = PROFILE_SPECS[profile]
    t_in, t_cache, t_out = token_mix if token_mix is not None else spec.token_mix
    return (t_in * m.cost.input + t_cache * m.cost.cache_read + t_out * m.cost.output) / 1_000_000.0


def compute_quota_burn_pct(
    m: NormalizedModel,
    profile: str = "general",
    token_mix: tuple[int, int, int] | None = None,
) -> float:
    """Compute monthly quota burn % per 1,000 standardized turns for a given profile."""
    if m.is_zero_cost or m.monthly_allowance == float("inf"):
        return 0.0

    allowance = m.monthly_allowance
    if allowance is None or allowance <= 0:
        return math.inf  # no published allowance: the model is dropped, not ranked
    turn_cost = compute_turn_cost(m, profile=profile, token_mix=token_mix)
    if turn_cost <= 0.0:
        return math.inf

    turns_per_mo = allowance / turn_cost
    if turns_per_mo <= 0.0:
        return math.inf  # not representable as a finite burn percentage
    return 1000.0 / turns_per_mo * 100.0


BURN_BASES = ("auto", "tokens", "estimate")


def resolve_burn_basis(
    basis: str, profile: str = "general", token_mix: tuple[int, int, int] | None = None
) -> str:
    """Resolve ``auto`` to ``estimate`` unless a custom token mix is given."""
    if basis not in BURN_BASES:
        raise ValueError(f"unknown burn basis {basis!r}; choose from {', '.join(BURN_BASES)}")
    if basis == "auto":
        return "tokens" if token_mix is not None else "estimate"
    return basis


def compute_burn_pct(
    m: NormalizedModel,
    profile: str = "general",
    token_mix: tuple[int, int, int] | None = None,
    basis: str = "auto",
) -> float:
    """Monthly quota burn % per 1,000 requests; the single entry point for every consumer.

    ``tokens`` synthesises it from a token mix. ``estimate`` uses the plan's estimated
    requests per month (computed from the console's per-model token profile) scaled by the
    model's effective price multiplier; models without an estimate fall back to ``tokens``.
    """
    if resolve_burn_basis(basis, profile, token_mix) == "estimate" and not m.is_zero_cost:
        est = m.request_estimate
        if est is not None and est.per_month > 0:
            if math.isinf(est.per_month):
                return 0.0
            mult = 1.0 if m.price_multiplier is None else m.price_multiplier
            return 1000.0 / est.per_month * 100.0 * mult
    return compute_quota_burn_pct(m, profile=profile, token_mix=token_mix)


def _aa_category_score(m: NormalizedModel, category: str) -> float | None:
    """Return a model's score for an AA category, when published."""
    if category == "intelligence":
        return m.aa_iq
    if category == "engineering":
        return m.aa_coding
    return m.aa_categories.get(category)


def _fallback_score(m: NormalizedModel) -> float:
    """First available AA score: intelligence, engineering, then any category."""
    for value in (m.aa_iq, m.aa_coding, *(m.aa_categories[k] for k in sorted(m.aa_categories))):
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
        if m.aa_iq is not None and m.aa_coding is not None:
            base_q = iq_weight * m.aa_iq + coding_weight * m.aa_coding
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
    token_mix: tuple[int, int, int] | None = None,
    weights: tuple[float, float] | None = None,
    burn_basis: str = "auto",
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
        m.composite_burn_pct = compute_burn_pct(
            m, profile=profile, token_mix=token_mix, basis=burn_basis
        )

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
