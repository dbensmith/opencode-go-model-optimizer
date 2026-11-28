"""Engines for Pareto ranking and capability tier allocation."""

from opencode_go_model_optimizer.engine.criteria import (
    SelectionCriteria,
    is_eligible_free,
    passes_privacy,
)
from opencode_go_model_optimizer.engine.diff import (
    ModelChange,
    SnapshotDiff,
    diff_snapshots,
)
from opencode_go_model_optimizer.engine.free_tier import rank_free_models, recency_key
from opencode_go_model_optimizer.engine.pareto import (
    BURN_BASES,
    PROFILE_SPECS,
    WORKLOAD_PROFILES,
    WorkloadProfile,
    compute_burn_pct,
    compute_quota_burn_pct,
    compute_turn_cost,
    effective_quality,
    evaluate_pareto,
    filter_benchmarked_models,
    model_burn,
)
from opencode_go_model_optimizer.engine.pricing import (
    PRICE_BASES,
    apply_price_basis,
)
from opencode_go_model_optimizer.engine.tiers import (
    PAID_TIERS,
    STANDARD_TIERS,
    BenchmarksUnavailableError,
    TierSelection,
    rank_catalog,
    select_tiers,
)

__all__ = [
    "BURN_BASES",
    "PAID_TIERS",
    "PRICE_BASES",
    "PROFILE_SPECS",
    "STANDARD_TIERS",
    "WORKLOAD_PROFILES",
    "BenchmarksUnavailableError",
    "ModelChange",
    "SelectionCriteria",
    "SnapshotDiff",
    "TierSelection",
    "WorkloadProfile",
    "apply_price_basis",
    "compute_burn_pct",
    "compute_quota_burn_pct",
    "compute_turn_cost",
    "diff_snapshots",
    "effective_quality",
    "evaluate_pareto",
    "filter_benchmarked_models",
    "is_eligible_free",
    "model_burn",
    "passes_privacy",
    "rank_catalog",
    "rank_free_models",
    "recency_key",
    "select_tiers",
]
