"""Snapshot drift diffing for catalog and tier assignment changes."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from opencode_go_model_optimizer.engine.criteria import SelectionCriteria
from opencode_go_model_optimizer.engine.tiers import STANDARD_TIERS, select_tiers
from opencode_go_model_optimizer.ingest.models import DEFAULT_PLAN, NormalizedModel, Snapshot
from opencode_go_model_optimizer.ingest.snapshot import plan_models
from opencode_go_model_optimizer.numbers import serialize_inf_float
from opencode_go_model_optimizer.timestamps import format_timestamp

ChangeType = Literal["added", "removed", "deprecated", "modified"]

PRICING_FIELDS = (
    "monthly_allowance",
    "input_cost",
    "output_cost",
    "cache_read_cost",
    "cache_write_cost",
    "multipliers",
    "requests_per_5h",
    "requests_per_week",
    "requests_per_month",
)

CAPABILITY_FIELDS = ("context", "max_output", "aa_iq", "aa_engineering", "speed_tps")

PRIVACY_FIELDS = (
    "trains_on_data",
    "retention_days",
    "zdr",
    "requires_global_region",
    "limited_regions",
    "agreement_valid_until",
)


class ModelChange(BaseModel):
    """A single catalog change for one model."""

    id: str
    change_type: ChangeType
    changes: dict[str, tuple[Any, Any]] = Field(default_factory=dict)


class SnapshotDiff(BaseModel):
    """Difference between two catalog snapshots and their tier assignments."""

    generated_at: str = ""
    old_opencode_fetched_at: str = ""
    old_intelligence_fetched_at: str | None = None
    new_opencode_fetched_at: str = ""
    new_intelligence_fetched_at: str | None = None
    plan: str = DEFAULT_PLAN
    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    status_changes: dict[str, dict[str, str]] = Field(default_factory=dict)
    pricing_changes: dict[str, dict[str, tuple[Any, Any]]] = Field(default_factory=dict)
    capability_changes: dict[str, dict[str, tuple[Any, Any]]] = Field(default_factory=dict)
    privacy_changes: dict[str, dict[str, tuple[Any, Any]]] = Field(default_factory=dict)
    tier_changes: dict[str, dict[str, str]] = Field(default_factory=dict)
    changes: list[ModelChange] = Field(default_factory=list)

    def has_changes(self) -> bool:
        """Return True when any catalog or tier change was detected."""
        return bool(
            self.added
            or self.removed
            or self.status_changes
            or self.pricing_changes
            or self.capability_changes
            or self.privacy_changes
            or self.tier_changes
        )


def _diff_fields(
    old_dict: dict[str, Any], new_dict: dict[str, Any], fields: tuple[str, ...]
) -> dict[str, tuple[Any, Any]]:
    """Return differing fields between two dictionaries."""
    return {
        field: (old_dict[field], new_dict[field])
        for field in fields
        if old_dict[field] != new_dict[field]
    }


def _pricing(m: NormalizedModel) -> dict[str, Any]:
    """Extract comparable pricing/allowance/request-estimate fields (active plan)."""
    est = m.request_estimate
    return {
        "monthly_allowance": serialize_inf_float(m.monthly_allowance),
        "input_cost": m.cost.input,
        "output_cost": m.cost.output,
        "cache_read_cost": m.cost.cache_read,
        "cache_write_cost": m.cost.cache_write,
        "multipliers": [mult.model_dump(mode="json") for mult in m.multipliers],
        "requests_per_5h": serialize_inf_float(est.per_5h) if est else None,
        "requests_per_week": serialize_inf_float(est.per_week) if est else None,
        "requests_per_month": serialize_inf_float(est.per_month) if est else None,
    }


def _capabilities(m: NormalizedModel) -> dict[str, Any]:
    """Extract comparable context/output limits and benchmark fields from a model."""
    return {
        "context": m.limit.context,
        "max_output": m.limit.output,
        "aa_iq": m.aa_iq,
        "aa_engineering": m.aa_engineering,
        "speed_tps": m.speed_tps,
    }


def _privacy(m: NormalizedModel) -> dict[str, Any]:
    """Extract comparable privacy fields (without the free-text note)."""
    if m.privacy is None:
        return dict.fromkeys(PRIVACY_FIELDS)
    return {f: getattr(m.privacy, f) for f in PRIVACY_FIELDS}


def diff_snapshots(
    old_snap: Snapshot,
    new_snap: Snapshot,
    plan: str = DEFAULT_PLAN,
    profile: str = "general",
) -> SnapshotDiff:
    """Compute catalog, pricing, status, and tier-assignment drift between snapshots."""
    old_models = plan_models(old_snap.models, plan)
    new_models = plan_models(new_snap.models, plan)
    old_by_id = {m.id: m for m in old_models}
    new_by_id = {m.id: m for m in new_models}

    added = sorted(new_by_id.keys() - old_by_id.keys())
    removed = sorted(old_by_id.keys() - new_by_id.keys())
    status_changes: dict[str, dict[str, str]] = {}
    pricing_changes: dict[str, dict[str, tuple[Any, Any]]] = {}
    capability_changes: dict[str, dict[str, tuple[Any, Any]]] = {}
    privacy_changes: dict[str, dict[str, tuple[Any, Any]]] = {}
    changes_by_id: dict[str, ModelChange] = {}

    def note(model_id: str, change_type: ChangeType, changes: dict[str, tuple[Any, Any]]) -> None:
        existing = changes_by_id.get(model_id)
        if existing:
            existing.changes.update(changes)
            if change_type == "deprecated":
                existing.change_type = "deprecated"
        else:
            changes_by_id[model_id] = ModelChange(
                id=model_id, change_type=change_type, changes=changes
            )

    for model_id in added:
        note(model_id, "added", {})
    for model_id in removed:
        note(model_id, "removed", {})

    for model_id in sorted(old_by_id.keys() & new_by_id.keys()):
        old_model = old_by_id[model_id]
        new_model = new_by_id[model_id]

        for fields, extractor, store in (
            (PRICING_FIELDS, _pricing, pricing_changes),
            (CAPABILITY_FIELDS, _capabilities, capability_changes),
            (PRIVACY_FIELDS, _privacy, privacy_changes),
        ):
            field_changes = _diff_fields(extractor(old_model), extractor(new_model), fields)
            if field_changes:
                store[model_id] = field_changes
                note(model_id, "modified", field_changes)

        if old_model.status != new_model.status:
            status_changes[model_id] = {"old": old_model.status, "new": new_model.status}
            change_type: ChangeType = (
                "deprecated" if new_model.status == "deprecated" else "modified"
            )
            note(model_id, change_type, {"status": (old_model.status, new_model.status)})

    criteria = SelectionCriteria(profile=profile, price_basis="list", plan=plan)
    old_tiers = select_tiers(old_models, criteria).primary
    new_tiers = select_tiers(new_models, criteria).primary
    tier_changes = {
        tier: {"old": old_tiers.get(tier, ""), "new": new_tiers.get(tier, "")}
        for tier in STANDARD_TIERS
        if old_tiers.get(tier, "") != new_tiers.get(tier, "")
    }

    return SnapshotDiff(
        generated_at=format_timestamp(datetime.now(UTC)),
        old_opencode_fetched_at=old_snap.opencode_fetched_at,
        old_intelligence_fetched_at=old_snap.intelligence_fetched_at,
        new_opencode_fetched_at=new_snap.opencode_fetched_at,
        new_intelligence_fetched_at=new_snap.intelligence_fetched_at,
        plan=plan,
        added=added,
        removed=removed,
        status_changes=status_changes,
        pricing_changes=pricing_changes,
        capability_changes=capability_changes,
        privacy_changes=privacy_changes,
        tier_changes=tier_changes,
        changes=[changes_by_id[model_id] for model_id in sorted(changes_by_id)],
    )
