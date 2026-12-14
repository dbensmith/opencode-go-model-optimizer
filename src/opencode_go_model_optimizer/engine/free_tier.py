"""Heuristic ranking for the zero-cost free tier."""

from collections.abc import Set as AbstractSet

from opencode_go_model_optimizer.engine.criteria import is_eligible_free
from opencode_go_model_optimizer.ingest.models import (
    DEFAULT_PLAN,
    NormalizedModel,
    matches_any_id,
)


def recency_key(m: NormalizedModel) -> tuple[tuple[int, ...], int, str]:
    """Deterministic recency key: release date desc, context desc, model id asc."""
    return (*(-ord(c) for c in m.release_date or ""), 0), -m.limit.context, m.id


def rank_free_models(
    models: list[NormalizedModel],
    skip_models: AbstractSet[str] | None = None,
    plan: str = DEFAULT_PLAN,
) -> list[NormalizedModel]:
    """Rank eligible free models by release date desc, context desc, model id asc."""
    skips = skip_models or frozenset()
    eligible = [m for m in models if is_eligible_free(m, plan) and not matches_any_id(m, skips)]
    return sorted(eligible, key=recency_key)
