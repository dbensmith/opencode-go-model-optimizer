"""Data models for OpenCode Go Model Optimizer."""

import math
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, PrivateAttr, field_serializer, field_validator

from opencode_go_model_optimizer.numbers import parse_inf_float, serialize_inf_float

PLANS: tuple[str, ...] = ("go", "go-plus", "go-teams")
SNAPSHOT_SCHEMA_VERSION = 4


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a naive or timezone-aware datetime to UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class TokenCost(BaseModel):
    """Token pricing in USD per 1M tokens; None means the price is not published."""

    input: float | None = None
    output: float | None = None
    cache_read: float | None = None
    cache_write: float | None = None


class PriceMultiplier(BaseModel):
    """A conditional price multiplier from the catalogue (peak hours, promo expiry)."""

    factor: float = 1.0
    when: dict[str, Any] = Field(default_factory=dict)


class ModelLimit(BaseModel):
    """Context and output token limits."""

    context: int = 0
    output: int = 0


class Privacy(BaseModel):
    """Data-handling and region requirements from the Go models API and docs Privacy section."""

    trains_on_data: bool | None = None
    retention_days: int | None = None  # None: "Not ZDR" or unknown
    zdr: bool | None = None  # True only for "0 days"
    # The workspace-level "Global" region requirement, from explicit docs text.
    requires_global_region: bool = False
    # API `go.limited_regions`: some countries are refused. This is *not* the same as
    # requiring the workspace's Global region setting, so it is advisory only.
    limited_regions: bool = False
    note: str | None = None
    agreement_valid_until: str | None = None  # ISO date


class RequestEstimate(BaseModel):
    """Estimated requests covered by one plan's allowance (inf = unlimited)."""

    per_5h: float = 0.0
    per_week: float = 0.0
    per_month: float = 0.0

    @field_validator("per_5h", "per_week", "per_month", mode="before")
    @classmethod
    def _parse_count(cls, value: Any) -> float:
        return parse_inf_float(value, default=0.0) or 0.0

    @field_serializer("per_5h", "per_week", "per_month", when_used="json")
    def _serialize_count(self, value: float) -> float | str:
        return serialize_inf_float(value)  # type: ignore[return-value]


class NormalizedModel(BaseModel):
    """Unified representation of a model in the OpenCode Go catalog."""

    id: str
    provider_id: str = "opencode-go"
    full_id: str = ""
    canonical_id: str = ""
    name: str = ""
    model_type: str = "chat"  # chat | embedding | image | decision
    status: str = "active"  # catalogue lifecycle, e.g. active, beta, preview, deprecated
    release_date: str = ""
    cost: TokenCost = Field(default_factory=TokenCost)
    limit: ModelLimit = Field(default_factory=ModelLimit)
    monthly_allowance: float | None = None  # USD limit (e.g. 15.0, 60.0, float('inf'))
    plan_allowances: dict[str, float] = Field(default_factory=dict)
    multipliers: list[PriceMultiplier] = Field(default_factory=list)
    privacy: Privacy | None = None
    request_estimates: dict[str, RequestEstimate] = Field(default_factory=dict)

    # Artificial Analysis benchmark metrics used by Pareto ranking
    aa_iq: float | None = None
    aa_engineering: float | None = None
    # Remaining AA Capability Indexes by short name (finance_and_accounting,
    # strategy_and_ops, legal, healthcare_and_medical, economics); intelligence
    # and engineering live in aa_iq/aa_engineering above.
    aa_categories: dict[str, float] = Field(default_factory=dict)
    speed_tps: float | None = None

    # Classification flags (derived only from published data)
    is_preview: bool = False
    is_zero_cost: bool = False

    # Assigned tier: "heavy", "balanced", "light", "free"
    tier: str | None = None

    # Ranking & Pareto metrics
    rank: int | None = None
    bpe: float | None = None
    is_pareto: bool | None = None
    composite_burn_pct: float | None = None
    effective_quality: float | None = None

    # Active plan's request estimate, set by ``apply_plan`` (not serialized).
    _request_estimate: RequestEstimate | None = PrivateAttr(default=None)

    # Effective multiplier applied to ``cost`` for this run (not serialized).
    _price_multiplier: float | None = PrivateAttr(default=None)

    @property
    def request_estimate(self) -> RequestEstimate | None:
        """Request estimate for the plan last applied with ``apply_plan``, if available."""
        return self._request_estimate

    @request_estimate.setter
    def request_estimate(self, value: RequestEstimate | None) -> None:
        self._request_estimate = value

    @property
    def price_multiplier(self) -> float | None:
        """Effective price multiplier applied to ``cost``, or None when none was applied."""
        return self._price_multiplier

    @price_multiplier.setter
    def price_multiplier(self, value: float | None) -> None:
        self._price_multiplier = value

    @field_validator("monthly_allowance", mode="before")
    @classmethod
    def validate_allowance(cls, value: Any) -> float | None:
        """Validate allowance, handling string 'unlimited' or float inf."""
        return parse_inf_float(value, default=None)

    @field_serializer("monthly_allowance", when_used="json")
    def serialize_allowance(self, value: float | None) -> float | str | None:
        """Serialize float inf as string 'unlimited' for RFC 8259 JSON compliance."""
        return serialize_inf_float(value)

    @field_validator("plan_allowances", mode="before")
    @classmethod
    def validate_plan_allowances(cls, value: Any) -> dict[str, float]:
        """Validate per-plan allowances mapping."""
        if not isinstance(value, dict):
            return {}
        result: dict[str, float] = {}
        for k, v in value.items():
            val = cls.validate_allowance(v)
            if val is not None:
                result[str(k)] = val
        return result

    @field_serializer("plan_allowances", when_used="json")
    def serialize_plan_allowances(self, value: dict[str, float]) -> dict[str, float | str]:
        """Serialize float inf as 'unlimited' for RFC 8259 JSON compliance."""
        return {k: serialize_inf_float(v) for k, v in value.items()}  # type: ignore[misc]

    def _update_classification_flags(self) -> None:
        """Derive flags from published data only (never from an id/name suffix)."""
        id_lower = self.id.lower()
        name_lower = self.name.lower()
        self.is_preview = any(
            token in text
            for token in ("preview", "experimental")
            for text in (id_lower, name_lower)
        )
        published = [p for p in self.published_prices() if p is not None]
        self.is_zero_cost = bool(published) and all(price == 0 for price in published)

    def published_prices(self) -> tuple[float | None, ...]:
        """Return the catalogue's published token prices (unpublished fields are None)."""
        return (self.cost.input, self.cost.output, self.cost.cache_read, self.cost.cache_write)

    def model_post_init(self, context: Any, /) -> None:
        """Derive helper flags and identifiers if not already set."""
        if not self.full_id:
            if "/" in self.id:
                self.full_id = self.id
            else:
                self.full_id = f"{self.provider_id}/{self.id}"

        self._update_classification_flags()


# Catalogue statuses that mean a model is no longer usable. Every other status
# (active, beta, preview, ...) is treated as available so a new lifecycle label
# upstream never silently hides a model from selection.
UNAVAILABLE_STATUSES: frozenset[str] = frozenset({"deprecated", "retired", "disabled"})


def is_model_available(m: NormalizedModel) -> bool:
    """Return whether a catalogue model is usable (its status is not terminal)."""
    return m.status.strip().lower() not in UNAVAILABLE_STATUSES


def classify_catalog_model(m: NormalizedModel, plan: str) -> tuple[str, str]:
    """Classify a model from published catalogue data only.

    Returns ``(kind, reason)`` where kind is ``free``, ``paid`` or ``dropped``. Unpublished
    prices are unknown (never zero), and no free/allowance signal is inferred from the id.
    """
    if not is_model_available(m):
        return "dropped", f"status is {m.status!r} (unavailable)"
    if m.model_type != "chat":
        return "dropped", f"not a text model (type {m.model_type!r})"
    required = (m.cost.input, m.cost.output, m.cost.cache_read)
    published = [price for price in m.published_prices() if price is not None]
    if any(price is None for price in required) or any(price < 0 for price in published):
        return "dropped", "price not published"
    allowance = m.plan_allowances.get(plan)
    if allowance is None:
        # ``apply_plan`` copies the published allowance for the active plan here.
        allowance = m.monthly_allowance
    if all(price == 0 for price in published):
        if allowance is not None:
            return "dropped", "catalogue inconsistency: zero price with a published allowance"
        return "free", "all published prices are 0 and no monthly allowance"
    if allowance is None:
        return "dropped", f"no published allowance for plan {plan}"
    if math.isinf(allowance):
        return "dropped", f"unlimited allowance for plan {plan}"
    return "paid", f"published allowance for plan {plan}"


def plan_allowance_for(m: NormalizedModel, plan: str) -> float | None:
    """Return the monthly allowance for ``plan``, or None."""
    return m.plan_allowances.get(plan)


def effective_plan(snap_plan: str, requested_plan: str, models: Sequence[NormalizedModel]) -> str:
    """Return the requested plan if any model has an allowance for it, else ``snap_plan``."""
    if any(plan_allowance_for(m, requested_plan) is not None for m in models):
        return requested_plan
    return snap_plan


def matches_any_id(m: NormalizedModel, ids: AbstractSet[str]) -> bool:
    """Return True if either ``m.id`` or ``m.full_id`` is present in ``ids``."""
    return m.id in ids or m.full_id in ids


class SnapshotMetadata(BaseModel):
    """Metadata describing a snapshot capture."""

    source_catalogue: str = ""
    source_docs: str = ""
    catalogue_count: int = 0
    benchmark_source: str = "none"  # "aa_live", "aa_cache", "aa_stale", or "none"
    benchmark_error: str | None = None
    # True when the benchmark failure was transient (rate limit/cooldown, 5xx, network).
    benchmark_error_transient: bool = False
    benchmark_stats: dict[str, Any] | None = None
    # Provenance per fetched source (catalogue, docs, models_dev): url, status, fetched_at,
    # sha256 and bytes of the raw body. Digests only; bodies are never stored.
    sources: dict[str, dict[str, Any]] = Field(default_factory=dict)


class Snapshot(BaseModel):
    """Normalized, timestamped snapshot of OpenCode Go models and pricing."""

    schema_version: int = SNAPSHOT_SCHEMA_VERSION
    opencode_fetched_at: str
    intelligence_fetched_at: str | None = None
    plan: str = "go"
    models: list[NormalizedModel] = Field(default_factory=list)
    metadata: SnapshotMetadata = Field(default_factory=SnapshotMetadata)
    warnings: list[str] = Field(default_factory=list)
