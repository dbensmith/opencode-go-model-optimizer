"""Shared builders for test data."""

from typing import Any

from opencode_go_model_optimizer.ingest.models import ModelLimit, NormalizedModel, TokenCost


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
