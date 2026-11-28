"""Formatters for catalog ranking outputs."""

import json
from collections.abc import Callable
from typing import Any

from opencode_go_model_optimizer.formatters.markdown import (
    format_multiplier,
    render_provenance_line,
)
from opencode_go_model_optimizer.formatters.table import (
    _append_column,
    _model_value_cells,
    _privacy_cell,
    _requests_cell,
    render_table,
)
from opencode_go_model_optimizer.ingest.models import NormalizedModel
from opencode_go_model_optimizer.numbers import json_count, json_multiplier
from opencode_go_model_optimizer.timestamps import provenance as make_provenance


def format_rank_table(
    ranked_models: list[NormalizedModel], provenance: dict[str, Any] | None = None
) -> str:
    """Format full Pareto catalog ranking as an ASCII table."""
    headers = [
        "Rank",
        "Model ID",
        "Tier",
        "BPE",
        "IQ",
        "Burn %",
        "Allowance",
        "Output Cost",
        "Release",
    ]

    rows: list[list[str]] = []
    for m in ranked_models:
        allow_str, cost_str, _ = _model_value_cells(m)
        rows.append(
            [
                str(m.rank or "-"),
                m.id,
                m.tier or "-",
                f"{m.bpe:.3f}" if m.bpe is not None else "-",
                f"{m.aa_iq:.1f}" if m.aa_iq is not None else "-",
                f"{m.composite_burn_pct:.1f}%" if m.composite_burn_pct is not None else "-",
                allow_str,
                cost_str,
                m.release_date or "-",
            ]
        )

    optional_columns: tuple[
        tuple[str, Callable[[NormalizedModel], bool], Callable[[NormalizedModel], str]],
        ...,
    ] = (
        ("Req/month", lambda m: m.request_estimate is not None, _requests_cell),
        ("Privacy", lambda m: m.privacy is not None, _privacy_cell),
        (
            "Price x",
            lambda m: m.price_multiplier is not None,
            lambda m: format_multiplier(m.price_multiplier),
        ),
    )
    for header, has_value, format_cell in optional_columns:
        if any(has_value(m) for m in ranked_models):
            _append_column(headers, rows, header, (format_cell(m) for m in ranked_models))

    header = render_provenance_line(provenance if provenance is not None else make_provenance())
    return f"{header}\n{render_table(headers, rows)}"


def format_rank_json(
    ranked_models: list[NormalizedModel], provenance: dict[str, Any] | None = None
) -> str:
    """Format full catalog ranking as a JSON object with provenance and ``models``."""
    data = []
    for m in ranked_models:
        item = m.model_dump(mode="json", exclude_none=True)
        for empty_key in ("canonical_id", "multipliers", "request_estimates"):
            if not item.get(empty_key):
                item.pop(empty_key, None)
        if m.request_estimate is not None:
            item["requests_per_month"] = json_count(m.request_estimate.per_month)
        if m.price_multiplier is not None:
            item["price_multiplier"] = json_multiplier(m.price_multiplier)
        data.append(item)
    return json.dumps(
        {**(provenance if provenance is not None else make_provenance()), "models": data},
        indent=2,
    )
