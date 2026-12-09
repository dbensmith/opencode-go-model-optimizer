"""Tests for ranking engines and capability tier allocator."""

import json
import math
from dataclasses import FrozenInstanceError
from unittest.mock import patch

import pytest

import opencode_go_model_optimizer.engine as engine_pkg
from opencode_go_model_optimizer.engine import (
    PROFILE_SPECS,
    WorkloadProfile,
    model_burn,
)
from opencode_go_model_optimizer.engine.criteria import (
    SelectionCriteria,
    has_benchmark_data,
    is_eligible_free,
)
from opencode_go_model_optimizer.engine.free_tier import rank_free_models, recency_key
from opencode_go_model_optimizer.engine.pareto import (
    compute_burn_pct,
    compute_turn_cost,
    effective_quality,
    evaluate_pareto,
)
from opencode_go_model_optimizer.engine.tiers import (
    BenchmarksUnavailableError,
    rank_catalog,
    select_tiers,
)
from opencode_go_model_optimizer.formatters.rank import format_rank_json
from opencode_go_model_optimizer.ingest.artificial_analysis import norm_name
from opencode_go_model_optimizer.ingest.catalogue import (
    apply_request_estimates,
    parse_catalogue_http,
)
from opencode_go_model_optimizer.ingest.console import RequestProfiles
from opencode_go_model_optimizer.ingest.models import (
    ModelLimit,
    NormalizedModel,
    Privacy,
    RequestEstimate,
    TokenCost,
    classify_catalog_model,
)
from opencode_go_model_optimizer.ingest.snapshot import apply_plan
from tests.conftest import CATALOGUE_HTTP_DATA, SYNTHETIC_AA_BENCHMARKS
from tests.factories import make_model


def _criteria(kw):
    if "skip_models" in kw:
        kw["skip_models"] = frozenset(kw["skip_models"])
    return SelectionCriteria(**kw)


def _tiers(models, **kw):
    return select_tiers(models, _criteria(kw)).primary


def _fallbacks(models, **kw):
    return select_tiers(models, _criteria(kw)).candidates


def _rank(models, **kw):
    return rank_catalog(models, _criteria(kw))


def _get_fixture_models() -> list[NormalizedModel]:
    models = parse_catalogue_http(CATALOGUE_HTTP_DATA)
    for model in models:
        benchmark = SYNTHETIC_AA_BENCHMARKS.get(norm_name(model.name))
        if benchmark is not None:
            model.aa_iq = benchmark["iq"]
            model.aa_coding = benchmark["coding"]
    # Console-profile estimates reproduce the old general mix as the burn basis.
    apply_request_estimates(models, RequestProfiles(default=(750, 60000, 250), by_model={}))
    return apply_plan(models, "go")


def test_free_ranking():
    models = _get_fixture_models()
    ranked = rank_free_models(models)

    # Newest release first: delta (2026-10-01), epsilon (2026-09-20), kappa (2026-08-25)
    assert [m.id for m in ranked] == ["delta-contributor", "epsilon-free", "kappa-free"]


def test_classification_uses_only_published_prices_and_allowances():
    """Free means all published prices are 0 and no allowance is published."""
    plain_free = make_model("plain-free")
    assert is_eligible_free(plain_free) is True

    missing = NormalizedModel(id="missing")
    assert is_eligible_free(missing) is False
    assert classify_catalog_model(missing, "go") == ("dropped", "price not published")

    odd = make_model("odd", plan_allowances={"go": 15.0})
    assert odd.is_zero_cost is True
    assert is_eligible_free(odd) is False
    assert classify_catalog_model(odd, "go")[1].startswith("catalogue inconsistency")

    unlimited = make_model("unlimited", plan_allowances={"go": float("inf")})
    assert is_eligible_free(unlimited) is False  # an allowance is not a free signal

    paid = make_model("paid", output=1.0, monthly_allowance=15.0, aa_iq=80.0)
    selection = select_tiers(
        [odd, paid, plain_free],
        SelectionCriteria(preferred_tiers={"free": "odd"}),
    )
    assert selection.primary["free"] == "opencode-go/plain-free"
    assert selection.excluded == [
        {
            "model_id": "opencode-go/odd",
            "reasons": ["catalogue inconsistency: zero price with a published allowance"],
        }
    ]


def test_published_data_classification_rules():
    """Only published prices, allowances and status decide the pricing class."""
    free = make_model("beam-contributor", name="Beam Contributor")  # suffix is not a signal
    assert classify_catalog_model(free, "go") == (
        "free",
        "all published prices are 0 and no monthly allowance",
    )
    assert is_eligible_free(free) is True

    priced = make_model("priced", input=1.0, output=2.0, plan_allowances={"go": 15.0}, aa_iq=80.0)
    assert classify_catalog_model(priced, "go")[0] == "paid"
    assert classify_catalog_model(priced, "go-plus") == (
        "dropped",
        "no published allowance for plan go-plus",
    )

    unlimited = make_model("unlimited", input=1.0, output=2.0, monthly_allowance=math.inf)
    assert classify_catalog_model(unlimited, "go")[1] == "unlimited allowance for plan go"

    missing = make_model(
        "missing", cost=TokenCost(input=None, output=1.0, cache_read=None, cache_write=None)
    )
    assert classify_catalog_model(missing, "go") == ("dropped", "price not published")

    inconsistent = make_model("odd", plan_allowances={"go": 15.0})
    assert classify_catalog_model(inconsistent, "go")[1].startswith("catalogue inconsistency")

    non_chat = make_model("embedding", model_type="embedding")
    assert classify_catalog_model(non_chat, "go")[1] == "not a text model (type 'embedding')"

    # Privacy filters run after classification: a dropped model reports the catalog reason
    # even when it also fails the privacy defaults.
    dropped = make_model(
        "no-allowance",
        input=1.0,
        output=2.0,
        plan_allowances={},
        privacy=Privacy(trains_on_data=True),
    )
    selection = select_tiers([priced, dropped], SelectionCriteria(plan="go"))
    assert {item["model_id"]: item["reasons"] for item in selection.excluded}[
        "opencode-go/no-allowance"
    ] == ["no published allowance for plan go"]


def test_lifecycle_statuses_are_available_unless_terminal():
    """Beta and preview models stay selectable; only terminal statuses are dropped."""
    beta_free = make_model("beta-free", status="beta", release_date="2026-12-06")
    preview_free = make_model("preview-free", status="preview", release_date="2026-11-01")
    deprecated_free = make_model("old-free", status="deprecated")

    assert classify_catalog_model(beta_free, "go")[0] == "free"
    assert classify_catalog_model(preview_free, "go")[0] == "free"
    assert classify_catalog_model(deprecated_free, "go") == (
        "dropped",
        "status is 'deprecated' (unavailable)",
    )

    assert [m.id for m in rank_free_models([beta_free, preview_free, deprecated_free])] == [
        "beta-free",
        "preview-free",
    ]

    beta_paid = make_model(
        "beta-paid", output=1.0, plan_allowances={"go": 15.0}, aa_iq=90.0, status="beta"
    )
    selection = select_tiers([beta_paid], SelectionCriteria())
    assert selection.primary["heavy"] == "opencode-go/beta-paid"


def test_selection_reports_excluded_models_with_reasons():
    models = [
        make_model("eligible", output=1.0, monthly_allowance=5.0, aa_iq=80.0),
        make_model("embedding", model_type="embedding"),
        make_model("free"),
        make_model(
            "global",
            output=1.0,
            monthly_allowance=5.0,
            aa_iq=80.0,
            privacy=Privacy(requires_global_region=True),
        ),
        make_model("incomplete", plan_allowances={"go": 15.0}),
        make_model("old", status="deprecated"),
        make_model(
            "train",
            output=1.0,
            monthly_allowance=5.0,
            aa_iq=80.0,
            privacy=Privacy(trains_on_data=True),
        ),
    ]

    selection = select_tiers(models, SelectionCriteria())

    assert [item["model_id"] for item in selection.excluded] == [
        "opencode-go/embedding",
        "opencode-go/global",
        "opencode-go/incomplete",
        "opencode-go/old",
        "opencode-go/train",
    ]
    reasons = {item["model_id"]: item["reasons"] for item in selection.excluded}
    assert reasons["opencode-go/embedding"] == ["not a text model (type 'embedding')"]
    assert "Global workspace region" in reasons["opencode-go/global"][0]
    assert reasons["opencode-go/incomplete"] == [
        "catalogue inconsistency: zero price with a published allowance"
    ]
    assert reasons["opencode-go/old"] == ["status is 'deprecated' (unavailable)"]
    assert "paid model trains" in reasons["opencode-go/train"][0]


def test_paid_models_without_plan_allowance_are_dropped_with_a_reason():
    paid = TokenCost(input=1.0, output=2.0, cache_read=0.2)
    go_only = make_model("go-only", cost=paid, plan_allowances={"go": 15.0}, aa_iq=90.0)
    both = make_model(
        "both",
        cost=paid,
        plan_allowances={"go": 15.0, "go-plus": 60.0, "go-teams": 100.0},
        aa_iq=80.0,
    )
    selection = select_tiers(
        apply_plan([go_only, both], "go-plus"), SelectionCriteria(plan="go-plus")
    )
    assert "opencode-go/both" in selection.primary.values()
    assert selection.excluded == [
        {
            "model_id": "opencode-go/go-only",
            "reasons": ["no published allowance for plan go-plus"],
        }
    ]

    unlimited_free = make_model(
        "unlimited-free",
        plan_allowances={"go": math.inf, "go-plus": math.inf, "go-teams": math.inf},
    )
    paid_model = make_model("paid", output=1.0, aa_iq=80.0)
    free_selection = select_tiers(
        apply_plan([unlimited_free, paid_model], "go"), SelectionCriteria()
    )
    assert free_selection.primary["free"] == ""
    assert free_selection.excluded == [
        {
            "model_id": "opencode-go/unlimited-free",
            "reasons": ["catalogue inconsistency: zero price with a published allowance"],
        }
    ]


def test_pareto_exclusions_use_benchmark_eligibility():
    benchmarked = make_model("benchmarked", input=1.0, output=2.0, aa_iq=80.0)
    unbenchmarked = make_model("unbenchmarked", input=1.0, output=2.0, monthly_allowance=10.0)

    selection = select_tiers([benchmarked, unbenchmarked], SelectionCriteria())
    assert selection.primary["heavy"] == "opencode-go/benchmarked"
    assert selection.excluded == [
        {
            "model_id": "opencode-go/unbenchmarked",
            "reasons": ["no Artificial Analysis benchmark for Pareto paid tiers"],
        }
    ]


def test_preferred_models_are_not_reported_as_excluded():
    benchmarked = make_model("benchmarked", input=1.0, output=2.0, aa_iq=80.0)
    unbenchmarked = make_model("unbenchmarked", input=1.0, output=2.0, monthly_allowance=10.0)

    selection = select_tiers(
        [benchmarked, unbenchmarked],
        SelectionCriteria(preferred_tiers={"heavy": "unbenchmarked"}),
    )
    assert selection.primary["heavy"] == "opencode-go/unbenchmarked"
    assert selection.excluded == []


def test_preferred_zero_cost_catalogue_anomaly_is_not_selected():
    anomaly = make_model(
        "anom",
        input=0.0,
        output=0.0,
        plan_allowances={"go": 15.0},
        monthly_allowance=15.0,
    )
    paid = make_model("paid", output=1.0, aa_iq=80.0)

    selection = select_tiers(
        [anomaly, paid],
        SelectionCriteria(preferred_tiers={"free": "anom"}),
    )

    assert selection.primary["free"] == ""
    assert all(
        selection.primary[tier] == "opencode-go/paid" for tier in ("heavy", "balanced", "light")
    )
    assert selection.excluded == [
        {
            "model_id": "opencode-go/anom",
            "reasons": ["catalogue inconsistency: zero price with a published allowance"],
        }
    ]


def test_free_ranking_deterministic_tie_breaking():
    older = make_model("model-b", release_date="2026-09-09", context=1000000)
    larger_context = make_model("model-a", release_date="2026-09-10", context=1000000)
    same_context = make_model("model-c", release_date="2026-09-10", context=500000)

    ranked = rank_free_models([same_context, older, larger_context])
    assert [m.id for m in ranked] == ["model-a", "model-c", "model-b"]

    tied_id = make_model("model-z", release_date="2026-09-10", context=500000)
    ranked_alphabetical = rank_free_models([tied_id, same_context])
    assert [m.id for m in ranked_alphabetical] == ["model-c", "model-z"]


def test_turn_cost_and_burn():
    m = make_model(
        "test-model",
        name="Test Model",
        monthly_allowance=80.0,
        input=0.30,
        output=1.20,
        cache_read=0.006,
        request_estimates={"go": RequestEstimate(per_5h=1000, per_week=2500, per_month=5000)},
    )
    apply_plan([m], "go")
    # turn cost: $80 allowance / 5000 estimated requests
    assert abs(compute_turn_cost(m) - 0.016) < 1e-9
    # burn per 1k turns: (1000 / 5000) * 100 = 20%
    assert abs(compute_burn_pct(m) - 20.0) < 1e-9


def test_pareto_evaluation():
    models = _get_fixture_models()
    alpha = next(m for m in models if m.id == "alpha-max")
    beta = next(m for m in models if m.id == "beta-flash")
    alpha.aa_iq = 45.0
    beta.aa_iq = 45.0
    evaluated = evaluate_pareto(models)
    assert len(evaluated) == len(models)

    by_id = {m.id: m for m in evaluated}
    assert all(m.effective_quality is not None for m in evaluated)
    assert by_id["alpha-max"].effective_quality == effective_quality(alpha)
    assert by_id["beta-flash"].effective_quality == effective_quality(beta)
    assert by_id["alpha-max"].composite_burn_pct is not None
    assert by_id["beta-flash"].composite_burn_pct is not None
    assert by_id["beta-flash"].bpe is not None
    # Inputs are never mutated
    assert alpha.composite_burn_pct is None and beta.bpe is None
    assert alpha.effective_quality is None and beta.effective_quality is None


def test_allocate_tiers():
    models = _get_fixture_models()
    tiers = _tiers(models)

    assert set(tiers.keys()) == {"heavy", "balanced", "light", "free"}
    assert tiers["heavy"] == "opencode-go/alpha-max"
    assert tiers["balanced"] == "opencode-go/beta-pro"
    assert tiers["light"] == "opencode-go/beta-flash"
    assert tiers["free"] == "opencode-go/epsilon-free"


def test_allocate_tiers_with_preferences_and_skips():
    models = _get_fixture_models()
    # Pin preferred model for light
    prefs = {"light": "opencode-go/alpha-max"}
    tiers = _tiers(models, preferred_tiers=prefs)
    assert tiers["light"] == "opencode-go/alpha-max"

    # Skip beta
    skips = {"beta-flash"}
    tiers_skipped = _tiers(models, skip_models=skips)
    assert "opencode-go/beta-flash" not in tiers_skipped.values()


def test_rank_catalog():
    models = _get_fixture_models()
    ranked = _rank(models)
    assert len(ranked) > 0
    assert ranked[0].rank == 1
    assert ranked[1].rank == 2


def test_recency_key():
    newer = make_model("mod1", release_date="2026-05-01", context=128000)
    older = make_model("mod2", release_date="2026-04-30", context=128000)
    larger_context = make_model("mod3", release_date="2026-05-01", context=256000)
    tied_id = make_model("mod4", release_date="2026-05-01", context=128000)

    assert recency_key(newer) < recency_key(older)
    assert recency_key(larger_context) < recency_key(newer)
    assert recency_key(newer) < recency_key(tied_id)


def test_compute_turn_cost_zero_cost():
    m = make_model("zero-m")
    assert compute_turn_cost(m) == 0.0


def test_compute_burn_pct_guards():
    # zero-cost model
    assert compute_burn_pct(make_model("zero")) == 0.0

    # unlimited estimate burns nothing
    m_unlimited = make_model(
        "unlimited",
        output=1.0,
        plan_allowances={"go": 15.0},
        request_estimates={
            "go": RequestEstimate(
                per_5h=float("inf"), per_week=float("inf"), per_month=float("inf")
            )
        },
    )
    apply_plan([m_unlimited], "go")
    assert compute_burn_pct(m_unlimited) == 0.0

    # no published estimate: infinite burn (previously fell back to synthetic tokens)
    m_missing = make_model("no-estimate", output=1.0, monthly_allowance=15.0)
    assert compute_burn_pct(m_missing) == float("inf")

    # zero allowance with no estimate is also infinite
    m_zero_allowance = make_model("zero-allowance", monthly_allowance=0.0, input=1.0, output=1.0)
    assert compute_burn_pct(m_zero_allowance) == float("inf")


def test_compute_burn_pct_uses_request_estimate():
    m = make_model(
        "estimated",
        input=1.0,
        output=1.0,
        plan_allowances={"go": 15.0},
        request_estimates={"go": RequestEstimate(per_5h=1000, per_week=2500, per_month=5000)},
    )
    apply_plan([m], "go")
    assert m.request_estimate is not None
    assert compute_burn_pct(m) == 20.0


def test_compute_burn_pct_without_estimate_is_inf():
    m = make_model("no-estimate", input=1.0, output=1.0, monthly_allowance=15.0)
    assert compute_burn_pct(m) == float("inf")


def test_effective_quality():
    # Both IQ and coding index present: general uses intelligence only
    m_both = make_model("m1", aa_iq=80.0, aa_coding=90.0)
    assert effective_quality(m_both) == 80.0
    # Engineering profile uses the engineering index
    assert effective_quality(m_both, profile="engineering") == 90.0
    # Explicit weights keep the legacy intelligence/coding blend
    assert abs(effective_quality(m_both, weights=(0.7, 0.3)) - (0.7 * 80.0 + 0.3 * 90.0)) < 1e-9

    # Only IQ present: engineering falls back to intelligence
    m_iq = make_model("m2", aa_iq=75.0)
    assert effective_quality(m_iq) == 75.0
    assert effective_quality(m_iq, profile="engineering") == 75.0

    # Only coding present: general falls back to engineering
    m_coding = make_model("m3", aa_coding=85.0)
    assert effective_quality(m_coding) == 85.0
    assert effective_quality(m_coding, profile="engineering") == 85.0

    # Neither present
    m_none = make_model("m4")
    assert effective_quality(m_none) == 0.0


def test_effective_quality_category_fallback():
    # Only a non-headline capability score: still benchmarked, used as quality
    m = make_model("cat-only", aa_categories={"legal": 66.0})
    assert has_benchmark_data(m) is True
    assert effective_quality(m) == 66.0
    assert effective_quality(m, profile="engineering") == 66.0


def test_evaluate_pareto_edge_cases():
    # No benchmarked models: deprecated or without aa_iq
    unbenchmarked = [
        make_model("m-paid", output=1.0, aa_iq=80.0, status="deprecated"),
        make_model("m-deprecated", status="deprecated", aa_iq=80.0),
        NormalizedModel(id="m-no-iq", aa_iq=None),
    ]
    res = evaluate_pareto(unbenchmarked)
    assert [m.id for m in res] == [m.id for m in unbenchmarked]
    assert [m.effective_quality for m in res] == [80.0, 80.0, 0.0]
    assert all(m.bpe is None for m in res)

    # Zero-cost models with AA data are benchmarked too: the higher quality wins at burn 0
    free_models = [
        make_model("m-preview", is_preview=True, aa_iq=80.0),
        make_model("m-zero", aa_iq=70.0),
    ]
    r_preview, r_zero = evaluate_pareto(free_models)
    assert r_preview.bpe is not None and r_zero.bpe is not None
    assert r_preview.is_pareto is True
    assert r_zero.is_pareto is False

    # Models with zero burn, extreme burn, and NaN guards
    # mA forces the priced path (is_zero_cost False) despite zero token prices, so burn is inf
    mA = NormalizedModel(
        id="mA",
        aa_iq=60.0,
        monthly_allowance=100.0,
        cost=TokenCost(input=0.0, output=0.0, cache_read=0.0),
    )
    mA.is_zero_cost = False
    mB = make_model("mB", aa_iq=50.0, monthly_allowance=50.0, input=1.0, output=2.0)
    mC = make_model("mC", aa_iq=0.0, monthly_allowance=50.0, input=1.0, output=2.0)
    m_coding = make_model("m_coding", aa_coding=70.0, monthly_allowance=50.0, input=1.0, output=2.0)
    models = [mA, mB, mC, m_coding]
    rA, _, rC, r_coding = evaluate_pareto(models)
    assert rA.composite_burn_pct == float("inf")
    assert rA.bpe is not None
    assert rC.bpe is not None
    assert r_coding.bpe is not None

    # Test extreme burn (inf/nan) and nan guards for burn_eff and qual_eff
    mD = make_model("mD", aa_iq=70.0, monthly_allowance=50.0, input=1.0, output=2.0)
    mE = make_model("mE", aa_iq=80.0, monthly_allowance=50.0, input=1.0, output=2.0)
    with patch(
        "opencode_go_model_optimizer.engine.pareto.compute_burn_pct",
        side_effect=[float("inf"), float("nan")],
    ):
        rD, rE = evaluate_pareto([mD, mE])
        assert rD.bpe == 0.0
        assert rE.bpe == 0.0

    # Test math.isnan(burn_eff) and math.isnan(qual_eff) fallback to 0.0
    mF = make_model("mF", aa_iq=70.0, monthly_allowance=50.0, input=1.0, output=2.0)
    mF.composite_burn_pct = 1.0
    # If peers have nan burn or nan iq
    with patch("math.isnan", side_effect=lambda val: True):
        # All isnan calls return True
        (rF,) = evaluate_pareto([mF])
        assert rF.bpe == 0.0


def test_allocate_tiers_pareto_comprehensive():
    # 1. Preferred tiers pinning
    models = _get_fixture_models()
    for idx, m in enumerate(models):
        m.aa_iq = 50.0 - idx
    tiers_pref = _tiers(models, preferred_tiers={"heavy": "opencode-go/beta-flash"})
    assert tiers_pref["heavy"] == "opencode-go/beta-flash"

    # 2. Multiple frontier models exercise the heavy and balanced quality bands.
    m1 = make_model("f-heavy", aa_iq=90.0, monthly_allowance=100.0, output=10.0)
    m2 = make_model("f-bal", aa_iq=60.0, monthly_allowance=100.0, output=5.0)
    m3 = make_model("f-light", aa_iq=30.0, monthly_allowance=100.0, output=2.0)
    m4 = make_model("sub-heavy", aa_iq=85.0, monthly_allowance=100.0, output=20.0)
    m5 = make_model("sub-bal", aa_iq=55.0, monthly_allowance=100.0, output=15.0)
    m6 = make_model("sub-light", aa_iq=25.0, monthly_allowance=100.0, output=5.0)
    m_free = make_model("free-1")
    catalog = [m1, m2, m3, m4, m5, m6, m_free]
    # Estimates reproducing the old general-mix turn costs as the burn basis.
    for m in catalog:
        if not m.is_zero_cost:
            turn = (
                750 * (m.cost.input or 0.0)
                + 60000 * (m.cost.cache_read or 0.0)
                + 250 * (m.cost.output or 0.0)
            ) / 1_000_000
            per_month = (m.monthly_allowance or 0.0) / turn if turn > 0 else 0.0
            m.request_estimates = {
                "go": RequestEstimate(
                    per_5h=per_month * 0.2, per_week=per_month * 0.5, per_month=per_month
                )
            }
    apply_plan(catalog, "go")

    tiers_cutoffs = _tiers(catalog)
    assert tiers_cutoffs["heavy"] == "opencode-go/f-heavy"
    # f-bal is the best quality-per-burn among models at least 60% as capable as heavy;
    # f-light is below the light quality floor, so light shares f-bal, the lowest-burn
    # model in the pool.
    assert tiers_cutoffs["balanced"] == "opencode-go/f-bal"
    assert tiers_cutoffs["light"] == "opencode-go/f-bal"
    assert tiers_cutoffs["free"] == "opencode-go/free-1"

    # 3. Small benchmarked list: tiers are still populated (sharing when needed)
    t_small = _tiers([m1, m2, m_free])
    assert set(t_small.keys()) == {"heavy", "balanced", "light", "free"}
    assert all(t_small.values())

    # 4. Single benchmarked model: all paid tiers share it.
    t_single = _tiers([m1])
    assert t_single["heavy"] == "opencode-go/f-heavy"
    assert t_single["balanced"] == "opencode-go/f-heavy"
    assert t_single["light"] == "opencode-go/f-heavy"
    assert t_single["free"] == ""

    # 5. Free tier fallback when free_pick is None but free_ranked is not empty
    t_free_pinned = _tiers(
        [m1, m2, m3, m_free],
        preferred_tiers={"balanced": "opencode-go/free-1"},
    )
    assert t_free_pinned["balanced"] == "opencode-go/free-1"
    assert t_free_pinned["free"] == "opencode-go/free-1"


def test_tier_rankings_pareto_burn_speed_and_recency_order():
    def model(mid, iq, burn, bpe, *, is_pareto=True, speed=0.0, release_date="2026-01-01"):
        return make_model(
            mid,
            aa_iq=iq,
            effective_quality=iq,
            monthly_allowance=100.0,
            output=5.0,
            is_pareto=is_pareto,
            bpe=bpe,
            composite_burn_pct=burn,
            speed_tps=speed,
            release_date=release_date,
        )

    pareto = model("pareto", 90.0, 2.0, 0.5)
    dominated = model("dominated", 90.0, 2.0, 0.9, is_pareto=False)
    lower_burn = model("lower-burn", 60.0, 2.0, 0.8)
    higher_burn = model("higher-burn", 60.0, 10.0, 0.8)
    faster = model("faster", 30.0, 1.0, 0.7, speed=100.0)
    slower = model("slower", 30.0, 1.0, 0.7, speed=50.0)
    newer = model("newer", 30.0, 1.0, 0.7, speed=50.0, release_date="2026-10-01")
    older = model("older", 30.0, 1.0, 0.7, speed=50.0, release_date="2026-09-01")

    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        heavy = select_tiers([dominated, pareto], SelectionCriteria(top_n=2))
        balanced = select_tiers([higher_burn, lower_burn], SelectionCriteria(top_n=2))
        light_speed = select_tiers([slower, faster], SelectionCriteria(top_n=2))
        light_recency = select_tiers([older, newer], SelectionCriteria(top_n=2))

    assert [m.id for m in heavy.tier_rankings["heavy"]] == ["pareto"]
    assert heavy.primary["heavy"] == "opencode-go/pareto"
    assert [m.id for m in balanced.tier_rankings["balanced"]] == ["lower-burn", "higher-burn"]
    assert [m.id for m in light_speed.tier_rankings["light"]] == ["faster", "slower"]
    assert [m.id for m in light_recency.tier_rankings["light"]] == ["newer", "older"]


def test_allocate_tiers_with_small_benchmarked_pool():
    m1 = make_model("m1", aa_iq=90.0, monthly_allowance=100.0, output=10.0)
    m2 = make_model("m2", aa_iq=80.0, monthly_allowance=100.0, output=5.0)
    m_low = make_model("m_low", aa_iq=20.0, monthly_allowance=100.0, output=20.0)
    catalog = [m1, m2, m_low]
    tiers = _tiers(catalog)
    assert set(tiers.keys()) == {"heavy", "balanced", "light", "free"}
    assert all(tiers[tier] for tier in ("heavy", "balanced", "light"))
    assert tiers["free"] == ""


def test_rank_catalog_annotates_tiers_and_skips():
    models = _get_fixture_models()
    for idx, m in enumerate(models):
        m.aa_iq = 50.0 - idx

    ranked_all = _rank(models)
    tiers = {m.tier for m in ranked_all if m.tier is not None}
    assert {"heavy", "free"} <= tiers
    assert any(m.tier is None for m in ranked_all)
    selection = _tiers(models)
    assert set(selection) == {"heavy", "balanced", "light", "free"}
    assert all(selection.values())

    ranked_skipped = _rank(models, skip_models={"alpha-max"})
    assert all(m.id != "alpha-max" for m in ranked_skipped)
    assert all(m.rank is not None for m in ranked_skipped)
    assert [m.rank for m in ranked_skipped] == list(range(1, len(ranked_skipped) + 1))
    skipped_tiers = {m.tier for m in ranked_skipped if m.tier is not None}
    assert "free" in skipped_tiers
    assert any(m.tier is None for m in ranked_skipped)
    # Remaining active models, including previews, stay in the Pareto ranking.
    assert any(m.id == "omega-preview" for m in ranked_skipped)


def test_rank_json_includes_effective_quality():
    model = make_model("benchmarked", aa_iq=80.0, aa_coding=90.0, output=1.0)
    criteria = SelectionCriteria(profile="engineering", weights=(0.2, 0.8))
    (item,) = json.loads(format_rank_json(rank_catalog([model], criteria)))["models"]

    assert item["effective_quality"] == 88.0


def test_model_roundtripping_and_allowance_normalization():
    # "unlimited", "inf", "+inf", "infinity"
    for s in ["unlimited", "inf", "+inf", "infinity", "UNLIMITED"]:
        m = NormalizedModel(id="m", monthly_allowance=s)
        assert m.monthly_allowance == float("inf")
        dumped = m.model_dump(mode="json")
        assert dumped["monthly_allowance"] == "unlimited"

    # float("inf")
    m_inf = NormalizedModel(id="m", monthly_allowance=float("inf"))
    assert m_inf.monthly_allowance == float("inf")
    assert m_inf.model_dump(mode="json")["monthly_allowance"] == "unlimited"

    # string number
    m_str = NormalizedModel(id="m", monthly_allowance="42.5")
    assert m_str.monthly_allowance == 42.5
    assert m_str.model_dump(mode="json")["monthly_allowance"] == 42.5

    # None
    m_none = NormalizedModel(id="m", monthly_allowance=None)
    assert m_none.monthly_allowance is None

    # invalid string / non-numeric object returns None
    m_invalid = NormalizedModel(id="m", monthly_allowance="not-a-number")
    assert m_invalid.monthly_allowance is None
    m_invalid_obj = NormalizedModel(id="m", monthly_allowance={"key": "val"})
    assert m_invalid_obj.monthly_allowance is None

    # full_id resolution when "/" is already in id
    m_slash = NormalizedModel(id="custom-provider/my-model")
    assert m_slash.full_id == "custom-provider/my-model"

    # full_id resolution when "/" is not in id
    m_noslash = NormalizedModel(id="my-model", provider_id="prov")
    assert m_noslash.full_id == "prov/my-model"


def test_min_context_filtering():
    models = _get_fixture_models()
    for idx, m in enumerate(models):
        m.aa_iq = 50.0 - idx

    # Test min_context filter in tier selection
    tiers_min_ctx = _tiers(models, min_context=500000)
    for model_id in tiers_min_ctx.values():
        if model_id:
            m = next(x for x in models if x.full_id == model_id)
            assert m.limit.context >= 500000

    # Test min_context filter in rank_catalog
    ranked_min_ctx = _rank(models, min_context=500000)
    assert len(ranked_min_ctx) > 0
    assert all(m.limit.context >= 500000 for m in ranked_min_ctx)


def test_workload_profiles():
    assert set(PROFILE_SPECS.keys()) == {"general", "engineering", "fast"}

    m = make_model(
        "test-mod",
        monthly_allowance=30.0,
        input=1.0,
        output=4.0,
        cache_read=0.2,
        aa_iq=50.0,
        aa_coding=40.0,
        speed_tps=120.0,
        request_estimates={"go": RequestEstimate(per_5h=600, per_week=1500, per_month=3000)},
    )
    apply_plan([m], "go")

    # Turn cost and burn derive from the console estimate, identical across profiles
    assert compute_turn_cost(m) == 0.01
    assert abs(compute_burn_pct(m) - (1000.0 / 3000.0 * 100.0)) < 1e-9
    with pytest.raises(KeyError):
        effective_quality(m, profile="unknown_profile")

    # Quality is the profile's AA category rating
    assert effective_quality(m, profile="general") == 50.0
    assert effective_quality(m, profile="engineering") == 40.0

    # Fast profile scales intelligence by TPS
    q_fast = effective_quality(m, profile="fast")
    expected_fast = 50.0 * (0.85 + 0.15 * min(2.0, 120.0 / 100.0))
    assert abs(q_fast - expected_fast) < 1e-6

    # Fast profile capped at 2.0x TPS
    m_hyper = make_model("hyper", aa_iq=50.0, aa_coding=40.0, speed_tps=300.0)
    q_hyper = effective_quality(m_hyper, profile="fast")
    assert abs(q_hyper - (50.0 * (0.85 + 0.15 * 2.0))) < 1e-6

    # Fast profile without TPS or zero TPS
    m_no_tps = make_model("no-tps", aa_iq=50.0, aa_coding=40.0)
    assert effective_quality(m_no_tps, profile="fast") == 50.0
    m_zero_tps = make_model("zero-tps", aa_iq=50.0, aa_coding=40.0, speed_tps=0.0)
    assert effective_quality(m_zero_tps, profile="fast") == 50.0

    # Evaluate pareto and allocate tiers with profiles
    models = _get_fixture_models()
    for idx, mod in enumerate(models):
        mod.aa_iq = 50.0 - idx
        mod.aa_coding = 45.0 - idx

    evaluated_eng = evaluate_pareto(models, profile="engineering")
    assert all(x.composite_burn_pct is not None for x in evaluated_eng)
    assert all(
        x.effective_quality == effective_quality(m, profile="engineering")
        for x, m in zip(evaluated_eng, models, strict=True)
    )

    tiers_eng = _tiers(models, profile="engineering")
    assert set(tiers_eng.keys()) == {"heavy", "balanced", "light", "free"}

    ranked_fast = _rank(models, profile="fast")
    assert len(ranked_fast) > 0


def test_pick_best_tie_breaking_deterministic():
    # Models tied on Pareto, BPE, burn, and speed use the deterministic recency key.
    m1 = make_model(
        "model-ctx-low",
        aa_iq=90.0,
        effective_quality=90.0,
        monthly_allowance=100.0,
        output=10.0,
        is_pareto=True,
        bpe=0.8,
        composite_burn_pct=5.0,
        speed_tps=50.0,
        release_date="2026-09-01",
        context=128000,
    )
    m2 = make_model(
        "model-ctx-high",
        aa_iq=90.0,
        effective_quality=90.0,
        monthly_allowance=100.0,
        output=10.0,
        is_pareto=True,
        bpe=0.8,
        composite_burn_pct=5.0,
        speed_tps=50.0,
        release_date="2026-09-01",
        context=256000,  # Higher context should win
    )
    m3 = make_model(
        "model-ctx-high-b",
        aa_iq=90.0,
        effective_quality=90.0,
        monthly_allowance=100.0,
        output=10.0,
        is_pareto=True,
        bpe=0.8,
        composite_burn_pct=5.0,
        speed_tps=50.0,
        release_date="2026-09-01",
        context=256000,  # Same context as m2, but 'model-ctx-high' < 'model-ctx-high-b'
    )
    m_no_burn = NormalizedModel(
        id="model-no-burn",
        aa_iq=90.0,
        effective_quality=90.0,
        monthly_allowance=100.0,
        cost=TokenCost(output=10.0),
        is_pareto=True,
        bpe=0.8,
        composite_burn_pct=None,  # None burn should be treated as inf (lose to valid burn)
        speed_tps=50.0,
        release_date="2026-09-01",
        limit=ModelLimit(context=500000),
    )
    m_free = make_model("free-tier-mod")

    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        res = _tiers([m1, m3, m_no_burn, m2, m_free])
        # Higher context wins (m2 beats m1), id ASC wins (m2 beats m3), burn 5.0 beats inf (m2 beats m_no_burn)
        assert res["heavy"] == "opencode-go/model-ctx-high"


def test_rank_catalog_pareto_deterministic_tie_breaking():
    m_burn_none = make_model(
        "mod-burn-none",
        aa_iq=80.0,
        effective_quality=80.0,
        output=5.0,
        monthly_allowance=100.0,
        bpe=0.5,
        composite_burn_pct=None,
    )
    m_burn_valid = make_model(
        "mod-burn-valid",
        aa_iq=80.0,
        effective_quality=80.0,
        output=5.0,
        monthly_allowance=100.0,
        bpe=0.5,
        composite_burn_pct=10.0,
    )
    m_tied_burn_a = make_model(
        "mod-tied-a",
        aa_iq=80.0,
        effective_quality=80.0,
        output=5.0,
        monthly_allowance=100.0,
        bpe=0.5,
        composite_burn_pct=10.0,
        context=500000,
    )
    m_tied_burn_b = make_model(
        "mod-tied-b",
        aa_iq=80.0,
        effective_quality=80.0,
        output=5.0,
        monthly_allowance=100.0,
        bpe=0.5,
        composite_burn_pct=10.0,
        context=1000000,  # Larger context beats mod-tied-a
    )

    models = [m_burn_none, m_burn_valid, m_tied_burn_a, m_tied_burn_b]
    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        ranked = _rank(models)

    ids = [m.id for m in ranked]
    # mod-tied-b (burn 10.0, 1M ctx) > mod-burn-valid/mod-tied-a (burn 10.0, 500k ctx / 0 ctx) > mod-burn-none (burn inf)
    assert ids[0] == "mod-tied-b"
    assert ids[-1] == "mod-burn-none"


def test_evaluate_pareto_clears_stale_metrics_and_respects_skips():
    m1 = make_model(
        "mod-1",
        aa_iq=90.0,
        output=10.0,
        monthly_allowance=100.0,
        bpe=0.99,
        is_pareto=True,
        effective_quality=1.0,
    )
    m2_unbenchmarked = NormalizedModel(
        id="mod-2",
        aa_iq=None,
        aa_coding=None,
        cost=TokenCost(output=5.0),
        monthly_allowance=100.0,
        bpe=0.88,
        is_pareto=True,
        effective_quality=88.0,
    )
    m3_skipped = make_model(
        "mod-3",
        aa_iq=95.0,
        output=1.0,
        monthly_allowance=100.0,
        bpe=0.95,
        is_pareto=True,
        effective_quality=77.0,
    )

    r1, r2, r3 = evaluate_pareto([m1, m2_unbenchmarked, m3_skipped], skip_models={"mod-3"})

    # m1 was benchmarked and evaluated
    assert r1.bpe is not None
    assert r1.is_pareto is True
    assert r1.effective_quality == 90.0

    # m2 was unbenchmarked: stale bpe, is_pareto, and effective_quality must be cleared
    assert r2.bpe is None
    assert r2.is_pareto is None
    assert r2.effective_quality == 0.0

    # m3 was skipped: burn and quality were computed, but stale bpe and is_pareto cleared
    assert r3.composite_burn_pct is not None
    assert r3.bpe is None
    assert r3.is_pareto is None
    assert r3.effective_quality == 95.0

    # The inputs keep their original values
    assert m2_unbenchmarked.bpe == 0.88 and m3_skipped.bpe == 0.95


def test_evaluate_pareto_skipped_model_does_not_dominate():
    # m_dom has higher quality and lower burn: if included, it would dominate m_sub
    m_dom = make_model(
        "dominant-model",
        aa_iq=95.0,
        monthly_allowance=100.0,
        output=1.0,
        request_estimates={"go": RequestEstimate(per_5h=80000, per_week=200000, per_month=400000)},
    )
    m_sub = make_model(
        "sub-model",
        aa_iq=80.0,
        monthly_allowance=100.0,
        output=10.0,
        request_estimates={"go": RequestEstimate(per_5h=8000, per_week=20000, per_month=40000)},
    )
    apply_plan([m_dom, m_sub], "go")

    # Without skip: m_sub BPE is penalized by m_dom
    bpe_with_dom = evaluate_pareto([m_dom, m_sub])[1].bpe
    assert bpe_with_dom is not None and bpe_with_dom < 1.0

    # With m_dom in skip_models: m_sub becomes the sole benchmarked model (BPE 1.0, is_pareto=True)
    r_dom, r_sub = evaluate_pareto([m_dom, m_sub], skip_models={"dominant-model"})
    assert r_sub.bpe == 1.0
    assert r_sub.is_pareto is True
    assert r_dom.bpe is None
    assert r_dom.is_pareto is None


def test_allocate_tiers_pareto_reuses_frontier_when_smaller_than_tiers():
    # Only 1 benchmarked paid model, 2 other active paid models without benchmarks, and 1 free model.
    # Pareto tiers may share a model rather than dropping to an unbenchmarked/dominated one.
    m_heavy = make_model("m-heavy", aa_iq=90.0, monthly_allowance=100.0, output=50.0)
    m_paid_other1 = make_model("m-paid-other1", monthly_allowance=80.0, output=20.0)
    m_paid_other2 = make_model("m-paid-other2", monthly_allowance=60.0, output=10.0)
    m_free = make_model("m-free")

    tiers = _tiers([m_heavy, m_paid_other1, m_paid_other2, m_free])
    assert set(tiers.keys()) == {"heavy", "balanced", "light", "free"}
    assert tiers["heavy"] == "opencode-go/m-heavy"
    assert tiers["balanced"] == "opencode-go/m-heavy"
    assert tiers["light"] == "opencode-go/m-heavy"
    assert tiers["free"] == "opencode-go/m-free"


def test_light_quality_floor_rejects_weak_zero_burn_model():
    strong = make_model("strong-cheap", aa_iq=50.0, output=1.0, monthly_allowance=100.0)
    weak_free = make_model("weak-free", aa_iq=10.0)

    tiers = _tiers([strong, weak_free])
    assert tiers["free"] == "opencode-go/weak-free"
    # Without the floor, zero burn would make weak-free the light pick.
    assert tiers["light"] == "opencode-go/strong-cheap"

    # The band is a floor, not a hard filter: with nothing else, the weak model still fills it.
    assert _tiers([weak_free])["light"] == "opencode-go/weak-free"


def test_zero_burn_model_wins_value_tiers_by_quality():
    free = make_model("free-strong", aa_iq=60.0)
    paid = make_model("paid-good", aa_iq=90.0, output=1.0, monthly_allowance=100.0)

    tiers = _tiers([free, paid])

    assert tiers["heavy"] == "opencode-go/paid-good"
    # Free has infinite value at zero burn, so it beats the higher-quality paid model here.
    assert tiers["balanced"] == "opencode-go/free-strong"


def test_free_tier_promotes_runner_up_when_pick_wins_a_paid_tier():
    # The newest free model is also the strongest, so it wins light; the runner-up takes free.
    best_free = make_model("best-free", aa_iq=90.0, release_date="2026-12-09")
    runner_free = make_model("runner-free", aa_iq=10.0, release_date="2026-12-01")
    paid = make_model("paid-weak", aa_iq=5.0, output=1.0, monthly_allowance=100.0)

    tiers = _tiers([best_free, runner_free, paid])

    assert tiers["light"] == "opencode-go/best-free"
    assert tiers["free"] == "opencode-go/runner-free"

    # A single free model has no runner-up, so it keeps the free tier.
    assert _tiers([best_free, paid])["free"] == "opencode-go/best-free"


def test_pareto_light_tier_ignores_dominated_models():
    # Regression: a non-Pareto model must not win a tier just because the better Pareto
    # model was already claimed by a neighbouring tier. Tiers may share a model instead.
    def model(mid, iq, *, is_pareto, bpe, burn, output):
        return make_model(
            mid,
            aa_iq=iq,
            effective_quality=iq,
            is_pareto=is_pareto,
            bpe=bpe,
            composite_burn_pct=burn,
            monthly_allowance=100.0,
            output=output,
        )

    m_heavy = model("m-heavy", 90.0, is_pareto=True, bpe=1.0, burn=50.0, output=10.0)
    m_bal = model("m-bal", 60.0, is_pareto=True, bpe=1.0, burn=5.0, output=5.0)
    m_light = model("m-light", 59.0, is_pareto=True, bpe=1.0, burn=1.0, output=1.0)
    # Dominated by m_light on both quality and burn, and not on the Pareto frontier.
    m_dominated = model("m-dominated", 20.0, is_pareto=False, bpe=0.2, burn=2.0, output=0.5)
    m_free = make_model("m-free")

    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        tiers = _tiers([m_heavy, m_bal, m_light, m_dominated, m_free])

    assert tiers["heavy"] == "opencode-go/m-heavy"
    # m-light has nearly the same quality as m-bal at a fifth of the burn, so it is both the
    # best-value balanced pick and the cheapest light pick.
    assert tiers["balanced"] == "opencode-go/m-light"
    assert tiers["light"] == "opencode-go/m-light"
    assert "opencode-go/m-dominated" not in tiers.values()


def test_pareto_heavy_picks_value_winner_within_top_quality_band():
    # Heavy is not simply max IQ: among frontier models within 10% of the best quality,
    # the best quality-per-burn wins. Balanced uses the 60% floor and its own value ranking.
    def model(mid, iq, burn):
        return make_model(
            mid,
            aa_iq=iq,
            effective_quality=iq,
            is_pareto=True,
            bpe=1.0,
            composite_burn_pct=burn,
            monthly_allowance=100.0,
            output=10.0,
        )

    m_max = model("m-max", 100.0, 100.0)
    m_heavy_value = model("m-heavy-value", 92.0, 30.0)
    m_mid = model("m-mid", 70.0, 5.0)
    m_light = model("m-light", 40.0, 1.0)
    m_free = make_model("m-free")

    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        tiers = _tiers([m_max, m_heavy_value, m_mid, m_light, m_free])

    assert tiers["heavy"] == "opencode-go/m-heavy-value"
    assert tiers["balanced"] == "opencode-go/m-mid"
    assert tiers["light"] == "opencode-go/m-light"


def test_evaluate_pareto_nan_burn_handling():
    m_nan = make_model("mod-nan", aa_iq=85.0, output=10.0, monthly_allowance=100.0)
    with patch(
        "opencode_go_model_optimizer.engine.pareto.compute_burn_pct",
        return_value=float("nan"),
    ):
        evaluated = evaluate_pareto([m_nan])
        assert evaluated[0].bpe == 0.0


def test_selection_and_ranking_do_not_mutate_inputs():
    models = _get_fixture_models()
    for idx, m in enumerate(models):
        m.aa_iq = 50.0 - idx
    before = [m.model_dump() for m in models]

    selection = select_tiers(models, SelectionCriteria(top_n=3))
    ranked = _rank(models)

    assert [m.model_dump() for m in models] == before
    assert any(m.bpe is not None for m in selection.models)
    assert all(m.rank is not None for m in ranked)


def test_rank_catalog_single_evaluate_pareto_call():
    models = _get_fixture_models()
    for idx, m in enumerate(models):
        m.aa_iq = 50.0 - idx

    call_count = 0
    real_eval = evaluate_pareto

    def counted_eval(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return real_eval(*args, **kwargs)

    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=counted_eval,
    ):
        ranked = _rank(models)
        assert len(ranked) > 0
        # Exactly 1 call, not 2
        assert call_count == 1


def test_output_token_and_cost_filtering():
    m_low_out = make_model(
        "mod-low-out",
        monthly_allowance=100.0,
        output=2.0,
        max_output=4000,
        aa_iq=80.0,
    )
    m_high_cost = make_model(
        "mod-high-cost",
        monthly_allowance=100.0,
        output=25.0,
        max_output=16000,
        aa_iq=85.0,
    )
    m_compliant = make_model(
        "mod-compliant",
        monthly_allowance=100.0,
        output=3.0,
        max_output=16000,
        aa_iq=75.0,
    )
    m_free = make_model("mod-free", max_output=16000)

    models = [m_low_out, m_high_cost, m_compliant, m_free]

    # Filtering by min_output=8000 excludes m_low_out
    tiers_out = _tiers(models, min_output=8000)
    assert "opencode-go/mod-low-out" not in tiers_out.values()

    # Filtering by max_output_cost=5.0 excludes m_high_cost
    tiers_cost = _tiers(models, max_output_cost=5.0)
    assert "opencode-go/mod-high-cost" not in tiers_cost.values()

    # Combined output-token and cost filters
    tiers_filtered = _tiers(models, min_output=8000, max_output_cost=5.0)
    assert "opencode-go/mod-low-out" not in tiers_filtered.values()
    assert "opencode-go/mod-high-cost" not in tiers_filtered.values()

    # In rank_catalog
    ranked = _rank(models, min_output=8000, max_output_cost=5.0)
    ranked_ids = [m.id for m in ranked]
    assert "mod-low-out" not in ranked_ids
    assert "mod-high-cost" not in ranked_ids
    assert "mod-compliant" in ranked_ids


def test_candidate_chains_top_n_1():
    models = _get_fixture_models()
    # top_n=1 returns single-element lists
    fallbacks_1 = _fallbacks(models, top_n=1)
    assert set(fallbacks_1.keys()) == {"heavy", "balanced", "light", "free"}
    for tier in ("heavy", "balanced", "light", "free"):
        assert len(fallbacks_1[tier]) <= 1

    # top_n=0 also returns primary-only lists
    fallbacks_0 = _fallbacks(models, top_n=0)
    assert set(fallbacks_0.keys()) == {"heavy", "balanced", "light", "free"}
    assert fallbacks_0 == fallbacks_1


def test_candidate_chains_pareto():
    models = _get_fixture_models()
    for idx, m in enumerate(models):
        m.aa_iq = 50.0 - idx

    fallbacks = _fallbacks(models, top_n=3)
    assert set(fallbacks.keys()) == {"heavy", "balanced", "light", "free"}
    assert len(fallbacks["heavy"]) <= 3
    assert len(fallbacks["free"]) >= 1


def test_allocate_tier_fallbacks_filters():
    m1 = make_model(
        "mod-1",
        monthly_allowance=100.0,
        output=2.0,
        context=100000,
        max_output=16000,
        aa_iq=80.0,
    )
    m2 = make_model(
        "mod-2",
        monthly_allowance=80.0,
        output=30.0,  # High cost
        context=50000,
        max_output=16000,
        aa_iq=70.0,
    )
    m3 = make_model(
        "mod-3",
        monthly_allowance=60.0,
        output=3.0,
        context=100000,
        max_output=2000,  # Low output
        aa_iq=60.0,
    )
    m_free = make_model("mod-f", context=100000, max_output=16000)

    models = [m1, m2, m3, m_free]
    fb = _fallbacks(
        models,
        top_n=3,
        min_context=60000,
        min_output=8000,
        max_output_cost=10.0,
    )
    all_assigned = [mid for candidates in fb.values() for mid in candidates]
    assert "opencode-go/mod-2" not in all_assigned
    assert "opencode-go/mod-3" not in all_assigned
    assert "opencode-go/mod-1" in all_assigned


def test_allocate_tier_fallbacks_top_n_truncation():
    free_models = [make_model(f"free-{i}", release_date=f"2026-09-0{i}") for i in range(1, 6)]
    paid_models = [
        make_model(
            f"paid-{i}",
            monthly_allowance=100.0,
            output=10.0,
            release_date=f"2026-09-0{i}",
            aa_iq=90.0,
        )
        for i in range(1, 10)
    ]
    fallbacks = _fallbacks(free_models + paid_models, top_n=2)
    assert len(fallbacks["free"]) == 2
    assert len(fallbacks["heavy"]) == 2


def test_quality_weights_override():
    m = make_model(
        "custom-mix",
        monthly_allowance=100.0,
        input=1.0,
        output=2.0,
        cache_read=0.01,
        aa_iq=60.0,
        aa_coding=40.0,
        speed_tps=100.0,
    )

    assert effective_quality(m, weights=(0.5, 0.5)) == 50.0
    assert effective_quality(m) == 60.0  # general profile: intelligence index only
    assert abs(effective_quality(m, weights=(1.0, 0.0)) - 60.0) < 1e-9
    (evaluated,) = evaluate_pareto([m], weights=(0.5, 0.5))
    assert evaluated.effective_quality == 50.0


def _burn_models() -> list[NormalizedModel]:
    return apply_plan(
        [
            make_model(
                "low-burn",
                input=0.1,
                output=0.1,
                aa_iq=50.0,
                aa_coding=50.0,
                plan_allowances={"go": 100.0},
                request_estimates={
                    "go": RequestEstimate(per_5h=40000, per_week=100000, per_month=200000)
                },
            ),
            make_model(
                "high-burn",
                input=1.0,
                output=1.0,
                aa_iq=60.0,
                aa_coding=60.0,
                plan_allowances={"go": 10.0},
                request_estimates={"go": RequestEstimate(per_5h=100, per_week=250, per_month=500)},
            ),
        ],
        "go",
    )


def test_max_burn_filtering_across_allocators():
    low = _burn_models()[0]
    high = _burn_models()[1]
    assert compute_burn_pct(low) < 1.0
    assert compute_burn_pct(high) > 1.0

    tiers = _tiers(_burn_models(), max_burn=1.0)
    assert high.full_id not in tiers.values()

    ranked = _rank(_burn_models(), max_burn=1.0)
    assert [m.id for m in ranked] == ["low-burn"]

    fallbacks = _fallbacks(_burn_models(), top_n=2, max_burn=1.0)
    flat = [model_id for candidates in fallbacks.values() for model_id in candidates]
    assert high.full_id not in flat
    assert low.full_id in flat


def test_weights_flow_through_pareto():
    low, high = _burn_models()
    ranked = _rank(
        [low, high],
        weights=(0.5, 0.5),
        max_burn=5.0,
    )
    assert [m.id for m in ranked] == ["low-burn"]
    assert ranked[0].bpe is not None
    assert ranked[0].composite_burn_pct is not None
    assert ranked[0].effective_quality == 50.0


def test_tier_selection_rankings():
    m1 = make_model("p1", output=10.0, monthly_allowance=100.0, aa_iq=90.0)
    m2 = make_model("p2", output=5.0, monthly_allowance=50.0, aa_iq=70.0)
    m3 = make_model("p3", output=1.0, monthly_allowance=20.0, aa_iq=50.0)
    m_free = make_model("free1")
    result = select_tiers([m1, m2, m3, m_free], SelectionCriteria())

    assert set(result.tier_rankings) == {"heavy", "balanced", "light"}
    for tier, ranking in result.tier_rankings.items():
        assert ranking
        assert ranking[0].full_id == result.primary[tier]
        assert all(model in result.models for model in ranking)
    assert result.primary["free"] == m_free.full_id


def test_profile_specs_sync_and_exports():
    assert set(PROFILE_SPECS.keys()) == {"general", "engineering", "fast"}

    for spec in PROFILE_SPECS.values():
        assert isinstance(spec, WorkloadProfile)

    assert PROFILE_SPECS["general"] == WorkloadProfile(
        aa_category="intelligence", speed_scaled=False
    )
    assert PROFILE_SPECS["engineering"] == WorkloadProfile(
        aa_category="engineering", speed_scaled=False
    )
    assert PROFILE_SPECS["fast"] == WorkloadProfile(aa_category="intelligence", speed_scaled=True)

    with pytest.raises(FrozenInstanceError):
        PROFILE_SPECS["general"].aa_category = "engineering"  # type: ignore[misc]

    for sym in ("WorkloadProfile", "PROFILE_SPECS", "model_burn"):
        assert sym in engine_pkg.__all__
        assert hasattr(engine_pkg, sym)


def test_model_burn_handles_none_and_numeric():
    assert model_burn(NormalizedModel(id="none-burn", composite_burn_pct=None)) == float("inf")
    assert model_burn(NormalizedModel(id="zero-burn", composite_burn_pct=0.0)) == 0.0
    assert model_burn(NormalizedModel(id="num-burn", composite_burn_pct=12.5)) == 12.5


def test_tier_ranking_and_catalog_tie_breaking():
    def frontier_model(
        mid: str,
        *,
        iq: float,
        burn: float,
        bpe: float,
        speed_tps: float,
        release_date: str,
    ) -> NormalizedModel:
        return make_model(
            mid,
            aa_iq=iq,
            effective_quality=iq,
            is_pareto=True,
            bpe=bpe,
            composite_burn_pct=burn,
            monthly_allowance=100.0,
            output=5.0,
            speed_tps=speed_tps,
            release_date=release_date,
        )

    # Heavy tier tie-break: same quality/burn/bpe -> speed_tps wins over newer release_date
    h_fast = frontier_model(
        "h-fast", iq=100.0, burn=20.0, bpe=1.0, speed_tps=200.0, release_date="2026-01-01"
    )
    h_newer = frontier_model(
        "h-newer", iq=100.0, burn=20.0, bpe=1.0, speed_tps=50.0, release_date="2026-10-01"
    )
    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        heavy_sel = select_tiers([h_newer, h_fast], SelectionCriteria(top_n=2))
    assert [m.id for m in heavy_sel.tier_rankings["heavy"]] == ["h-fast", "h-newer"]
    assert heavy_sel.primary["heavy"] == "opencode-go/h-fast"

    # Balanced tier tie-break: does NOT include speed_tps, so newer release_date wins over speed
    # Keep a higher-quality model outside the balanced value winner so both tie in balanced_pool.
    b_top = frontier_model(
        "b-top", iq=100.0, burn=50.0, bpe=1.0, speed_tps=100.0, release_date="2026-05-01"
    )
    b_fast = frontier_model(
        "b-fast", iq=70.0, burn=10.0, bpe=0.9, speed_tps=300.0, release_date="2026-01-01"
    )
    b_newer = frontier_model(
        "b-newer", iq=70.0, burn=10.0, bpe=0.9, speed_tps=20.0, release_date="2026-10-01"
    )
    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        bal_sel = select_tiers([b_top, b_fast, b_newer], SelectionCriteria(top_n=3))
    assert [m.id for m in bal_sel.tier_rankings["balanced"][:2]] == ["b-newer", "b-fast"]
    assert bal_sel.primary["balanced"] == "opencode-go/b-newer"

    # Light tier tie-break: burn asc first, then speed_tps desc before release_date
    l_cheapest = frontier_model(
        "l-cheap", iq=20.0, burn=1.0, bpe=1.0, speed_tps=10.0, release_date="2026-01-01"
    )
    l_tied_fast = frontier_model(
        "l-tied-fast", iq=30.0, burn=2.0, bpe=0.8, speed_tps=200.0, release_date="2026-01-01"
    )
    l_tied_newer = frontier_model(
        "l-tied-newer", iq=30.0, burn=2.0, bpe=0.8, speed_tps=10.0, release_date="2026-10-01"
    )
    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        light_sel = select_tiers([l_tied_newer, l_tied_fast, l_cheapest], SelectionCriteria())
    assert [m.id for m in light_sel.tier_rankings["light"]] == [
        "l-cheap",
        "l-tied-fast",
        "l-tied-newer",
    ]

    # select_tiers general_paid fallback includes speed_tps while rank_catalog does NOT
    m_anchor = frontier_model(
        "m-anchor", iq=100.0, burn=50.0, bpe=1.0, speed_tps=50.0, release_date="2026-05-01"
    )
    m_sub_fast = frontier_model(
        "m-sub-fast", iq=50.0, burn=5.0, bpe=0.8, speed_tps=250.0, release_date="2026-01-01"
    )
    m_sub_newer = frontier_model(
        "m-sub-newer", iq=50.0, burn=5.0, bpe=0.8, speed_tps=25.0, release_date="2026-11-01"
    )
    pool = [m_anchor, m_sub_newer, m_sub_fast]
    with patch(
        "opencode_go_model_optimizer.engine.tiers.evaluate_pareto",
        side_effect=lambda models, **kwargs: models,
    ):
        sel = select_tiers(pool, SelectionCriteria(top_n=3))
        ranked = rank_catalog(pool, SelectionCriteria())

    # heavy_pool has only m_anchor, so remaining candidates come from general_paid (speed_tps wins)
    assert sel.candidates["heavy"] == [
        "opencode-go/m-anchor",
        "opencode-go/m-sub-fast",
        "opencode-go/m-sub-newer",
    ]
    # rank_catalog omits speed_tps, so release_date breaks the tie in favor of m-sub-newer
    assert [m.id for m in ranked] == ["m-anchor", "m-sub-newer", "m-sub-fast"]


@pytest.mark.parametrize("allocator", [select_tiers, rank_catalog], ids=["select", "rank"])
def test_missing_aa_is_a_hard_failure(allocator):
    models = [
        make_model("unbenchmarked-paid", monthly_allowance=50.0, output=1.0),
        make_model("unbenchmarked-free"),
    ]

    with pytest.raises(BenchmarksUnavailableError, match="no eligible models have benchmark data"):
        allocator(models, SelectionCriteria(top_n=2))


def test_free_model_with_aa_can_win_a_paid_tier():
    free = make_model("free-quality", aa_iq=90.0)
    paid = make_model("paid-mid", aa_iq=40.0, output=1.0, monthly_allowance=50.0)

    selection = select_tiers([free, paid], SelectionCriteria())

    assert selection.primary["free"] == "opencode-go/free-quality"
    assert selection.primary["heavy"] == "opencode-go/free-quality"


@pytest.mark.parametrize("allocator", [select_tiers, rank_catalog], ids=["select", "rank"])
@pytest.mark.parametrize(
    "scenario",
    ["skipped", "privacy", "context", "deprecated", "non-chat"],
)
def test_ineligible_paid_aa_is_a_hard_failure(allocator, scenario):
    overrides = {
        "aa_iq": 80.0,
        "monthly_allowance": 50.0,
        "output": 1.0,
        "context": 100000,
    }
    criteria = SelectionCriteria()
    if scenario == "skipped":
        criteria = SelectionCriteria(skip_models={"benchmarked"})
    elif scenario == "privacy":
        overrides["privacy"] = Privacy(trains_on_data=True)
    elif scenario == "context":
        criteria = SelectionCriteria(min_context=200000)
    elif scenario == "deprecated":
        overrides["status"] = "deprecated"
    else:
        overrides["model_type"] = "embedding"

    with pytest.raises(BenchmarksUnavailableError, match="no eligible models"):
        allocator([make_model("benchmarked", **overrides)], criteria)


def test_coding_only_paid_benchmark_satisfies_aa_requirement():
    model = make_model("coding-only", aa_coding=85.0, monthly_allowance=15.0, output=1.0)

    selection = select_tiers([model], SelectionCriteria())
    ranked = rank_catalog([model], SelectionCriteria())

    assert selection.primary["heavy"] == "opencode-go/coding-only"
    assert ranked[0].tier == "heavy"
    assert ranked[0].effective_quality == 85.0
