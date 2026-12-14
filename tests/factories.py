"""Shared builders for test data."""

import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from opencode_go_model_optimizer.ingest.catalogue import _FIVE_HOUR_FRACTION, _WEEK_FRACTION
from opencode_go_model_optimizer.ingest.models import (
    SNAPSHOT_SCHEMA_VERSION,
    ModelLimit,
    NormalizedModel,
    RequestEstimate,
    Snapshot,
    SnapshotMetadata,
    TokenCost,
)
from opencode_go_model_optimizer.ingest.snapshot import save_snapshot


def make_model(
    id: str = "m",
    *,
    input: float | None = None,
    output: float | None = None,
    cache_read: float | None = None,
    context: int | None = None,
    max_output: int | None = None,
    **overrides: Any,
) -> NormalizedModel:
    """Build a model, optionally shortcutting its nested cost and limit values."""
    cost = {"input": input, "output": output, "cache_read": cache_read, "cache_write": None}
    limit = {"context": context, "output": max_output}
    cost_given = any(value is not None for value in (input, output, cache_read))
    limit = {key: value for key, value in limit.items() if value is not None}
    if cost_given and "cost" in overrides:
        raise ValueError("cost shortcuts cannot be combined with cost=")
    if limit and "limit" in overrides:
        raise ValueError("limit shortcuts cannot be combined with limit=")
    if cost_given or "cost" not in overrides:
        overrides["cost"] = TokenCost(
            **{key: 0.0 if value is None else value for key, value in cost.items()}
        )
    if limit:
        overrides["limit"] = ModelLimit(**limit)
    priced = any(price and price > 0 for price in cost.values())
    if priced and "plan_allowances" not in overrides and "monthly_allowance" not in overrides:
        # Synthetic paid fixtures publish an allowance so they survive classification.
        overrides["plan_allowances"] = {"go": 100.0}
    return NormalizedModel(id=id, **overrides)


def make_snapshot(
    models: Iterable[NormalizedModel] = (),
    *,
    plan: str = "go",
    fetched_at: str = "2026-01-01T00:00:00Z",
    metadata: SnapshotMetadata | None = None,
    **overrides: Any,
) -> Snapshot:
    """Build a Snapshot; any field (including ``schema_version``) can be overridden."""
    fields: dict[str, Any] = {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "opencode_fetched_at": fetched_at,
        "plan": plan,
        "models": list(models),
        "metadata": SnapshotMetadata() if metadata is None else metadata,
        **overrides,
    }
    return Snapshot(**fields)


def write_snapshot(path: Path, models: Iterable[NormalizedModel] = (), **kwargs: Any) -> Path:
    """Build a snapshot with :func:`make_snapshot` and save it to ``path``."""
    save_snapshot(make_snapshot(models, **kwargs), path)
    return path


def make_frontier_model(
    mid: str = "m",
    *,
    iq: float,
    burn: float = 0.0,
    bpe: float = 1.0,
    **overrides: Any,
) -> NormalizedModel:
    """Build a Pareto-frontier model with the tier-ranking test defaults.

    Defaults mirror the former local engine-test factories:
    ``aa_iq=effective_quality=iq``, ``is_pareto=True``, ``bpe=bpe``,
    ``composite_burn_pct=burn``, ``monthly_allowance=100.0`` and ``output=5.0``.
    Pass ``speed_tps``, ``release_date``, ``output``, ``is_pareto`` or
    ``monthly_allowance`` explicitly to reproduce a specific former factory.
    """
    fields: dict[str, Any] = {
        "aa_iq": iq,
        "effective_quality": iq,
        "is_pareto": True,
        "bpe": bpe,
        "composite_burn_pct": burn,
        "monthly_allowance": 100.0,
        "output": 5.0,
        **overrides,
    }
    return make_model(mid, **fields)


def general_mix_turn_cost(m: NormalizedModel) -> float:
    """General-mix USD cost of one turn: 750 in, 60k cache reads, 250 out tokens."""
    return (
        750 * (m.cost.input or 0.0)
        + 60000 * (m.cost.cache_read or 0.0)
        + 250 * (m.cost.output or 0.0)
    ) / 1_000_000


def request_estimate(per_month: float) -> RequestEstimate:
    """Split a monthly request count into the console's 5-hour and weekly windows."""
    return RequestEstimate(
        per_5h=per_month * _FIVE_HOUR_FRACTION,
        per_week=per_month * _WEEK_FRACTION,
        per_month=per_month,
    )


def attach_general_mix_estimates(
    models: list[NormalizedModel], plan: str = "go"
) -> list[NormalizedModel]:
    """Attach general-mix request estimates so tier assignment has finite burns.

    Mirrors the former ``test_diff._with_estimates`` helper: zero-cost models are
    skipped, and the plan allowance falls back to the model's monthly allowance.
    """
    for m in models:
        if m.is_zero_cost:
            continue
        turn = general_mix_turn_cost(m)
        allowance = m.plan_allowances.get(plan, m.monthly_allowance)
        if turn > 0 and allowance and math.isfinite(allowance):
            m.request_estimates = {plan: request_estimate(allowance / turn)}
    return models


def descending_aa(
    models: list[NormalizedModel], *, engineering: bool = False
) -> list[NormalizedModel]:
    """Assign descending AA scores in place: ``aa_iq=50-idx`` (engineering: 45-idx)."""
    for idx, m in enumerate(models):
        m.aa_iq = 50.0 - idx
        if engineering:
            m.aa_engineering = 45.0 - idx
    return models
