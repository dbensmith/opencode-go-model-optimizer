"""Selection criteria and shared eligibility rules."""

from dataclasses import dataclass, field
from datetime import datetime

from opencode_go_model_optimizer.ingest.models import NormalizedModel, classify_catalog_model


@dataclass(frozen=True)
class SelectionCriteria:
    """Immutable bundle of filters and Pareto ranking parameters."""

    top_n: int = 1
    preferred_tiers: dict[str, str] = field(default_factory=dict)
    skip_models: frozenset[str] = frozenset()
    # OpenCode Go workspace privacy defaults. Everything is opt-in:
    # - Global-region models are blocked.
    # - Paid endpoints that train on request data are blocked.
    # - Free endpoints that train on request data are blocked (disables those free models).
    allow_global_region: bool = False
    allow_paid_training: bool = False
    allow_free_training: bool = False
    max_retention_days: int | None = None
    require_zdr: bool = False
    min_context: int = 0
    min_output: int = 0
    max_output_cost: float | None = None
    max_burn: float | None = None
    profile: str = "general"
    token_mix: tuple[int, int, int] | None = None
    weights: tuple[float, float] | None = None
    # Price multiplier basis: now | blended (7-day average) | worst (7-day max) | list (ignore).
    price_basis: str = "blended"
    # Quota burn basis: tokens (synthetic mix) | estimate (computed request estimates) |
    # auto (estimate unless --tokens or a non-general profile asks for the synthetic model).
    burn_basis: str = "auto"
    at: datetime | None = None  # reference UTC time; None = current time
    plan: str = "go"  # active plan used for published allowance lookups


def has_benchmark_data(m: NormalizedModel) -> bool:
    """Return whether a model has Artificial Analysis benchmark data."""
    return m.aa_iq is not None or m.aa_coding is not None or bool(m.aa_categories)


def catalogue_eligibility_reason(m: NormalizedModel, *, plan: str) -> str | None:
    """Return why published catalogue data excludes a model, or None when classified."""
    kind, reason = classify_catalog_model(m, plan)
    return reason if kind == "dropped" else None


def privacy_reason(m: NormalizedModel, c: SelectionCriteria) -> str | None:
    """Return why privacy criteria exclude a model (applied after catalogue checks)."""
    p = m.privacy
    if p is None:
        if c.require_zdr or c.max_retention_days is not None:
            return "excluded by privacy criteria"
        return None
    if p.requires_global_region and not c.allow_global_region:
        return "requires Global workspace region (enable --allow-global-region)"
    if p.trains_on_data:
        free = classify_catalog_model(m, c.plan)[0] == "free"
        if free and not c.allow_free_training:
            return "free model trains on request data (enable --allow-free-training)"
        if not free and not c.allow_paid_training:
            return "paid model trains on request data (enable --allow-paid-training)"
    if (c.require_zdr and p.zdr is not True) or (
        c.max_retention_days is not None
        and (p.retention_days is None or p.retention_days > c.max_retention_days)
    ):
        return "excluded by privacy criteria"
    return None


def passes_privacy(m: NormalizedModel, c: SelectionCriteria) -> bool:
    """Return True when a model satisfies the privacy and region criteria."""
    return privacy_reason(m, c) is None


def is_eligible_free(m: NormalizedModel, plan: str = "go") -> bool:
    """Return whether published prices and allowances put a model in the free pool."""
    return classify_catalog_model(m, plan)[0] == "free"


def exclusion_reasons(m: NormalizedModel, c: SelectionCriteria) -> list[str]:
    """Why a model cannot take a paid or free tier slot, with the drop reason first."""
    kind, reason = classify_catalog_model(m, c.plan)
    if kind == "dropped":
        return [reason]
    privacy = privacy_reason(m, c)
    if privacy is not None:
        return [privacy]
    if kind == "free":
        return []
    return (
        [] if has_benchmark_data(m) else ["no Artificial Analysis benchmark for Pareto paid tiers"]
    )
