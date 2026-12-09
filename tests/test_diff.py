"""Tests for snapshot drift diffing."""

import math

import pytest

from opencode_go_model_optimizer.engine.diff import diff_snapshots
from opencode_go_model_optimizer.engine.tiers import BenchmarksUnavailableError
from opencode_go_model_optimizer.ingest.models import (
    NormalizedModel,
    RequestEstimate,
    Snapshot,
    SnapshotMetadata,
)
from tests.factories import make_model


def _snapshot(opencode_fetched_at: str, models: list[NormalizedModel]) -> Snapshot:
    return Snapshot(
        schema_version=4,
        opencode_fetched_at=opencode_fetched_at,
        plan="go",
        models=models,
        metadata=SnapshotMetadata(),
    )


def _with_estimates(models: list[NormalizedModel]) -> list[NormalizedModel]:
    """Attach general-mix request estimates so tier assignment has finite burns."""
    for m in models:
        if m.is_zero_cost:
            continue
        turn = (
            750 * (m.cost.input or 0.0)
            + 60000 * (m.cost.cache_read or 0.0)
            + 250 * (m.cost.output or 0.0)
        ) / 1_000_000
        allowance = m.plan_allowances.get("go", m.monthly_allowance)
        if turn > 0 and allowance and math.isfinite(allowance):
            per_month = allowance / turn
            m.request_estimates = {
                "go": RequestEstimate(
                    per_5h=per_month * 0.2, per_week=per_month * 0.5, per_month=per_month
                )
            }
    return models


def _old_models() -> list[NormalizedModel]:
    return _with_estimates(
        [
            make_model(
                "changing-model",
                name="Changing Model",
                status="active",
                release_date="2026-01-01",
                monthly_allowance=15.0,
                plan_allowances={"go": 15.0},
                input=1.0,
                output=2.0,
                context=200000,
                aa_iq=70.0,
                aa_engineering=65.0,
            ),
            make_model(
                "removed-model",
                name="Removed Model",
                monthly_allowance=60.0,
                plan_allowances={"go": 60.0},
                input=0.5,
                output=1.0,
                aa_iq=60.0,
                aa_engineering=55.0,
            ),
            make_model(
                "unlimited-model",
                name="Unlimited Model",
                monthly_allowance=float("inf"),
                plan_allowances={"go": float("inf")},
                is_zero_cost=True,
            ),
        ]
    )


def _new_models() -> list[NormalizedModel]:
    return _with_estimates(
        [
            make_model(
                "changing-model",
                name="Changing Model",
                status="deprecated",
                release_date="2026-01-01",
                monthly_allowance=30.0,
                plan_allowances={"go": 30.0},
                input=1.5,
                output=3.0,
                context=200000,
                aa_iq=70.0,
                aa_engineering=65.0,
            ),
            make_model(
                "added-model",
                name="Added Model",
                monthly_allowance=100.0,
                plan_allowances={"go": 100.0},
                input=0.2,
                output=0.4,
                aa_iq=80.0,
                aa_engineering=75.0,
            ),
            make_model(
                "unlimited-model",
                name="Unlimited Model",
                monthly_allowance=float("inf"),
                plan_allowances={"go": float("inf")},
                is_zero_cost=True,
            ),
        ]
    )


def test_diff_snapshots_detects_all_change_kinds():
    diff = diff_snapshots(
        _snapshot("2026-01-01T00:00:00Z", _old_models()),
        _snapshot("2026-02-01T00:00:00Z", _new_models()),
        plan="go",
    )

    assert diff.old_opencode_fetched_at == "2026-01-01T00:00:00Z"
    assert diff.new_opencode_fetched_at == "2026-02-01T00:00:00Z"
    assert diff.old_intelligence_fetched_at is None
    assert diff.new_intelligence_fetched_at is None
    assert diff.generated_at.endswith("Z")
    assert diff.plan == "go"
    assert diff.added == ["added-model"]
    assert diff.removed == ["removed-model"]
    assert diff.status_changes == {"changing-model": {"old": "active", "new": "deprecated"}}
    assert diff.pricing_changes["changing-model"] == {
        "monthly_allowance": (15.0, 30.0),
        "input_cost": (1.0, 1.5),
        "output_cost": (2.0, 3.0),
        "requests_per_5h": (2400.0, 3200.0),
        "requests_per_week": (6000.0, 8000.0),
        "requests_per_month": (12000.0, 16000.0),
    }
    assert diff.tier_changes["heavy"] == {
        "old": "opencode-go/changing-model",
        "new": "opencode-go/added-model",
    }
    assert diff.tier_changes["balanced"] == {
        "old": "opencode-go/removed-model",
        "new": "opencode-go/added-model",
    }
    assert diff.tier_changes["light"] == {
        "old": "opencode-go/removed-model",
        "new": "opencode-go/added-model",
    }
    assert "free" not in diff.tier_changes
    assert diff.has_changes() is True

    changes = {change.id: change for change in diff.changes}
    assert changes["added-model"].change_type == "added"
    assert changes["removed-model"].change_type == "removed"
    assert changes["changing-model"].change_type == "deprecated"
    assert changes["changing-model"].changes["status"] == ("active", "deprecated")


def test_diff_snapshots_no_changes():
    snap = _snapshot("2026-01-01T00:00:00Z", _old_models())
    diff = diff_snapshots(snap, snap, plan="go")

    assert diff.has_changes() is False
    assert diff.added == []
    assert diff.removed == []
    assert diff.status_changes == {}
    assert diff.pricing_changes == {}
    assert diff.tier_changes == {}
    assert diff.changes == []


def test_diff_snapshots_detects_benchmark_changes():
    old_models = _old_models()
    new_models = _new_models()
    new_models[0].aa_iq = 75.0
    new_models[0].aa_engineering = 70.0

    diff = diff_snapshots(
        _snapshot("2026-01-01T00:00:00Z", old_models),
        _snapshot("2026-02-01T00:00:00Z", new_models),
    )

    assert diff.has_changes() is True
    assert "changing-model" in diff.pricing_changes
    assert diff.capability_changes["changing-model"]["aa_iq"] == (70.0, 75.0)
    assert diff.capability_changes["changing-model"]["aa_engineering"] == (65.0, 70.0)


def test_capability_changes_detected_and_rendered():
    from opencode_go_model_optimizer.formatters import format_diff_table

    old = make_model(
        "cap",
        context=100,
        max_output=10,
        input=1.0,
        output=2.0,
        monthly_allowance=15.0,
        aa_iq=50.0,
        speed_tps=100.0,
    )
    new = make_model(
        "cap",
        context=200,
        max_output=10,
        input=1.0,
        output=2.0,
        monthly_allowance=15.0,
        aa_iq=55.0,
        aa_engineering=40.0,
    )
    diff = diff_snapshots(_snapshot("a", [old]), _snapshot("b", [new]))

    assert diff.capability_changes == {
        "cap": {
            "context": (100, 200),
            "aa_iq": (50.0, 55.0),
            "aa_engineering": (None, 40.0),
            "speed_tps": (100.0, None),
        }
    }
    assert diff.has_changes()
    assert diff.changes[0].change_type == "modified"
    assert "context" in diff.changes[0].changes
    table = format_diff_table(diff)
    assert "Capability / benchmark changes:" in table
    assert "speed_tps" in table

    same = diff_snapshots(_snapshot("a", [old]), _snapshot("b", [old]))
    assert same.capability_changes == {}


def test_diff_snapshots_requires_eligible_paid_benchmarks():
    old_models = _old_models()
    new_models = _new_models()
    for model in [*old_models, *new_models]:
        model.aa_iq = None
        model.aa_engineering = None

    with pytest.raises(BenchmarksUnavailableError, match="AA data is missing or failed"):
        diff_snapshots(
            _snapshot("2026-01-01T00:00:00Z", old_models),
            _snapshot("2026-02-01T00:00:00Z", new_models),
        )
