"""Tests for output formatters."""

import json
from datetime import UTC, datetime

import pytest

from opencode_go_model_optimizer import formatters
from opencode_go_model_optimizer.engine.criteria import SelectionCriteria
from opencode_go_model_optimizer.engine.diff import ModelChange, SnapshotDiff
from opencode_go_model_optimizer.formatters.diff import (
    _format_diff_value,
    format_diff_json,
    format_diff_table,
)
from opencode_go_model_optimizer.formatters.markdown import (
    fence_for,
    format_multiplier,
    is_number,
    render_details_block,
    render_mermaid_flowchart,
    sanitize_mermaid_id,
)
from opencode_go_model_optimizer.formatters.rank import format_rank_json, format_rank_table
from opencode_go_model_optimizer.formatters.select import (
    explain_tiers,
    format_select_all_compact,
    format_select_all_env,
    format_select_all_github_output,
    format_select_all_json,
    format_select_all_table,
    format_select_compact,
    format_select_env,
    format_select_github_output,
    format_select_json,
    format_select_table,
    select_json_payload,
    settings_payload,
    tier_display_names,
)
from opencode_go_model_optimizer.formatters.table import _append_column, render_table
from opencode_go_model_optimizer.ingest.models import (
    PriceMultiplier,
    Privacy,
    RequestEstimate,
)
from tests.factories import make_model


def _select_blocks(tiers):
    """Required names/snapshot/settings blocks for select JSON."""
    return {
        "names": {tier: "" for tier in tiers},
        "snapshot_info": {"source": "file", "benchmark_source": "none"},
        "settings": {"profile": "general"},
    }


def test_format_select_json():
    tiers = {"heavy": "opencode-go/alpha", "free": "opencode-go/delta"}
    stamps = {
        "generated_at": "2026-11-10T00:00:02Z",
        "opencode_fetched_at": "2026-11-10T00:00:00Z",
        "intelligence_fetched_at": "2026-11-09T23:00:00Z",
    }
    res = format_select_json(tiers, plan="go-plus", provenance=stamps, **_select_blocks(tiers))
    data = json.loads(res)
    assert data["plan"] == "go-plus"
    assert not {"mode", "method", "fallback", "requested_mode"} & data.keys()
    assert {key: data[key] for key in stamps} == stamps
    assert data["tiers"] == tiers
    assert data["names"] == {"heavy": "", "free": ""}

    # Display names mirror tiers when given
    names = {"heavy": "Alpha", "free": "Delta Free"}
    res_names = format_select_json(
        tiers, names=names, snapshot_info={"source": "file"}, settings={}
    )
    data_names = json.loads(res_names)
    assert data_names["names"] == names
    assert list(data_names)[:3] == ["plan", "tiers", "names"]

    # Default provenance
    res2 = format_select_json(tiers, **_select_blocks(tiers))
    data2 = json.loads(res2)
    assert set(stamps) <= data2.keys()
    assert data2["generated_at"].endswith("Z")

    # With explanations
    expl = {"heavy": {"model_id": "opencode-go/alpha", "turn_cost_usd": 0.005}}
    res3 = format_select_json(tiers, explanations=expl, **_select_blocks(tiers))
    data3 = json.loads(res3)
    assert "profile" not in data3
    assert data3["explanations"] == expl


def test_format_select_json_excluded_is_additive():
    tiers = {"heavy": "opencode-go/alpha"}
    excluded = [
        {
            "model_id": "opencode-go/global",
            "reasons": ["requires Global workspace region (enable --allow-global-region)"],
        }
    ]
    data = json.loads(
        format_select_json(
            tiers,
            explanations={"heavy": {"model_id": tiers["heavy"]}},
            excluded=excluded,
            **_select_blocks(tiers),
        )
    )
    assert data["excluded"] == excluded
    assert "excluded" not in json.loads(format_select_json(tiers, **_select_blocks(tiers)))


def test_format_select_all_json_collection():
    stamps = {
        "generated_at": "2026-11-10T00:00:02Z",
        "opencode_fetched_at": "2026-11-10T00:00:00Z",
        "intelligence_fetched_at": "2026-11-09T23:00:00Z",
    }
    plans = {
        plan: select_json_payload(
            {"heavy": f"opencode-go/{plan}-heavy"},
            plan=plan,
            provenance=stamps,
            names={"heavy": f"{plan} heavy"},
            snapshot_info={"source": "file"},
            settings={},
        )
        for plan in ("go", "go-plus", "go-teams")
    }
    data = json.loads(format_select_all_json(plans, primary_plan="go-plus"))
    assert data["schema_version"] == 1
    assert list(data["plans"]) == ["go", "go-plus", "go-teams"]
    assert data["plan"] == "go-plus"
    assert data["tiers"] == {"heavy": "opencode-go/go-plus-heavy"}
    assert data["plans"]["go-teams"]["plan"] == "go-teams"
    assert {key: data[key] for key in stamps} == stamps


def test_format_select_all_json_nests_profiles():
    stamps = {
        "generated_at": "2026-11-10T00:00:02Z",
        "opencode_fetched_at": "2026-11-10T00:00:00Z",
        "intelligence_fetched_at": "2026-11-09T23:00:00Z",
    }

    def payload(plan: str, profile: str) -> dict[str, object]:
        return select_json_payload(
            {"heavy": f"opencode-go/{plan}-{profile}-heavy"},
            plan=plan,
            provenance=stamps,
            names={"heavy": f"{plan} {profile} heavy"},
            snapshot_info={"source": "file"},
            settings={"profile": profile},
        )

    profiles = {
        profile: {plan: payload(plan, profile) for plan in ("go", "go-plus")}
        for profile in ("general", "engineering")
    }
    data = json.loads(
        format_select_all_json(profiles["general"], primary_plan="go", profiles=profiles)
    )
    assert data["tiers"] == {"heavy": "opencode-go/go-general-heavy"}
    assert data["plans"]["go"]["profiles"]["engineering"]["tiers"] == {
        "heavy": "opencode-go/go-engineering-heavy"
    }
    assert data["plans"]["go-plus"]["profiles"]["general"]["settings"] == {"profile": "general"}
    # Top level mirrors the primary plan, profiles included.
    assert data["profiles"] == data["plans"]["go"]["profiles"]
    # Profile payloads do not nest further profiles.
    assert "profiles" not in data["profiles"]["engineering"]


def test_format_select_all_compact_and_env():
    tiers = {
        "go": {"heavy": "opencode-go/alpha", "balanced": "", "free": "opencode-go/free"},
        "go-plus": {"heavy": "opencode-go/beta", "balanced": "", "free": "opencode-go/free"},
    }
    names = {"go": {"heavy": "Alpha"}, "go-plus": {"heavy": "Beta"}}
    compact = format_select_all_compact(tiers, names=names)
    assert compact.splitlines() == [
        "go heavy opencode-go/alpha Alpha",
        "go free opencode-go/free",
        "go-plus heavy opencode-go/beta Beta",
        "go-plus free opencode-go/free",
    ]

    env = format_select_all_env(tiers, names=names)
    assert 'OPENCODE_MODEL_PLANS="go,go-plus"' in env
    assert 'OPENCODE_MODEL_GO_HEAVY="opencode-go/alpha"' in env
    assert 'OPENCODE_MODEL_GO_PLUS_HEAVY_NAME="Beta"' in env

    github = format_select_all_github_output(tiers, names=names)
    assert "plans=go,go-plus" in github
    assert "go_heavy=opencode-go/alpha" in github
    assert "go_plus_heavy_name=Beta" in github


def test_format_select_all_table_has_plan_column():
    m_go = make_model("alpha", name="Alpha", monthly_allowance=10.0)
    m_plus = make_model("alpha", name="Alpha", monthly_allowance=100.0)
    plans = {
        "go": ({"heavy": "opencode-go/alpha"}, [m_go]),
        "go-plus": ({"heavy": "opencode-go/alpha"}, [m_plus]),
    }
    table = format_select_all_table(plans)
    assert "| Plan" in table
    assert "Allowance" in table
    assert "Allowance (go)" not in table
    assert "$10.00" in table
    assert "$100.00" in table


def test_tier_display_names():
    named = make_model("alpha", name="Alpha Max")
    unnamed = make_model("beta")
    models = [named, unnamed]

    tiers = {
        "heavy": "opencode-go/alpha",
        "balanced": "opencode-go/beta",
        "light": "opencode-go/missing",
        "free": "",
    }
    assert tier_display_names(tiers, models) == {
        "heavy": "Alpha Max",
        "balanced": "",
        "light": "",
        "free": "",
    }


def test_format_select_compact():
    tiers = {"heavy": "opencode-go/alpha", "balanced": "", "free": "opencode-go/delta"}
    compact = format_select_compact(tiers)
    lines = compact.splitlines()
    assert len(lines) == 2
    assert "heavy opencode-go/alpha" in lines
    assert "free opencode-go/delta" in lines

    # Display names are appended alongside the model IDs
    named = format_select_compact(tiers, names={"heavy": "Alpha Max", "free": "Delta"})
    named_lines = named.splitlines()
    assert "heavy opencode-go/alpha Alpha Max" in named_lines
    assert "free opencode-go/delta Delta" in named_lines

    # A tier without a name keeps its two-field line
    partial = format_select_compact(tiers, names={"heavy": "Alpha Max"})
    assert "free opencode-go/delta" in partial.splitlines()


def test_format_select_env():
    tiers = {
        "heavy": "opencode-go/zeta-pro",
        "balanced": "opencode-go/beta-flash",
        "light": "opencode-go/eta-flash",
        "free": "opencode-go/theta-flash",
    }
    env_str = format_select_env(tiers)
    assert 'OPENCODE_MODEL_HEAVY="opencode-go/zeta-pro"' in env_str
    assert 'OPENCODE_MODEL_BALANCED="opencode-go/beta-flash"' in env_str
    assert 'OPENCODE_MODEL_LIGHT="opencode-go/eta-flash"' in env_str
    assert 'OPENCODE_MODEL_FREE="opencode-go/theta-flash"' in env_str

    # Display names are exposed as <TIER>_NAME variables alongside the IDs
    named_env = format_select_env(tiers, names={"heavy": "Zeta Pro", "free": "Theta Flash"})
    assert 'OPENCODE_MODEL_HEAVY_NAME="Zeta Pro"' in named_env
    assert 'OPENCODE_MODEL_FREE_NAME="Theta Flash"' in named_env
    assert 'OPENCODE_MODEL_BALANCED_NAME=""' in named_env

    # Missing tier defaults to empty string
    partial = {"heavy": "opencode-go/zeta"}
    partial_env = format_select_env(partial)
    assert 'OPENCODE_MODEL_HEAVY="opencode-go/zeta"' in partial_env
    assert 'OPENCODE_MODEL_BALANCED=""' in partial_env
    assert 'OPENCODE_MODEL_LIGHT=""' in partial_env
    assert 'OPENCODE_MODEL_FREE=""' in partial_env


def test_format_select_github_output():
    tiers = {
        "heavy": "opencode-go/zeta-pro",
        "balanced": "opencode-go/beta-flash",
        "light": "opencode-go/eta-flash",
        "free": "opencode-go/theta-flash",
    }
    gh_str = format_select_github_output(tiers)
    assert "heavy=opencode-go/zeta-pro" in gh_str
    assert "balanced=opencode-go/beta-flash" in gh_str
    assert "light=opencode-go/eta-flash" in gh_str
    assert "free=opencode-go/theta-flash" in gh_str

    # Display names are exposed as <tier>_name outputs alongside the IDs
    named_gh = format_select_github_output(tiers, names={"heavy": "Zeta Pro", "free": "Theta"})
    assert "heavy_name=Zeta Pro" in named_gh
    assert "free_name=Theta" in named_gh
    assert "balanced_name=" in named_gh

    # Missing tier defaults to empty string
    partial = {"heavy": "opencode-go/zeta"}
    partial_gh = format_select_github_output(partial)
    assert "heavy=opencode-go/zeta" in partial_gh
    assert "balanced=" in partial_gh
    assert "light=" in partial_gh
    assert "free=" in partial_gh


def test_provenance_in_env_github_and_table_outputs():
    tiers = {"heavy": "opencode-go/alpha"}
    stamps = {
        "generated_at": "2026-11-28T07:00:12Z",
        "opencode_fetched_at": "2026-11-28T07:00:10Z",
        "intelligence_fetched_at": "2026-11-27T21:00:00Z",
    }
    env = format_select_env(tiers, provenance=stamps)
    assert 'OPENCODE_MODEL_GENERATED_AT="2026-11-28T07:00:12Z"' in env
    assert 'OPENCODE_MODEL_OPENCODE_FETCHED_AT="2026-11-28T07:00:10Z"' in env
    assert 'OPENCODE_MODEL_INTELLIGENCE_FETCHED_AT="2026-11-27T21:00:00Z"' in env

    github = format_select_github_output(tiers, provenance=stamps)
    assert "generated_at=2026-11-28T07:00:12Z" in github
    assert "opencode_fetched_at=2026-11-28T07:00:10Z" in github
    assert "intelligence_fetched_at=2026-11-27T21:00:00Z" in github

    for table in (
        format_select_table(tiers, [make_model("alpha")], provenance=stamps),
        format_rank_table([make_model("alpha")], stamps),
    ):
        assert table.splitlines()[0] == (
            "Generated: 2026-11-28T07:00:12Z | OpenCode data: 2026-11-28T07:00:10Z | "
            "Intelligence data: 2026-11-27T21:00:00Z"
        )

    null_stamps = {**stamps, "intelligence_fetched_at": None}
    assert "Intelligence data: -" in format_rank_table([], null_stamps).splitlines()[0]


def test_formatters_with_fallbacks():
    tiers = {
        "heavy": "opencode-go/mod-h1",
        "balanced": "opencode-go/mod-b1",
        "light": "opencode-go/mod-l1",
        "free": "opencode-go/mod-f1",
    }
    fallbacks = {
        "heavy": ["opencode-go/mod-h1", "opencode-go/mod-h2"],
        "balanced": ["opencode-go/mod-b1", "opencode-go/mod-b2"],
        "light": ["opencode-go/mod-l1", "opencode-go/mod-l2"],
        "free": ["opencode-go/mod-f1", "opencode-go/mod-f2"],
    }

    # JSON format with fallbacks
    res_json = format_select_json(tiers, fallbacks=fallbacks, **_select_blocks(tiers))
    data = json.loads(res_json)
    assert data["fallbacks"] == fallbacks

    # Env format with fallbacks and display names
    names = {t: f"{t.title()} Model" for t in tiers}
    res_env = format_select_env(tiers, fallbacks=fallbacks, names=names)
    assert 'OPENCODE_MODEL_HEAVY="opencode-go/mod-h1"' in res_env
    assert 'OPENCODE_MODEL_HEAVY_FALLBACKS="opencode-go/mod-h1,opencode-go/mod-h2"' in res_env
    assert 'OPENCODE_MODEL_FREE_FALLBACKS="opencode-go/mod-f1,opencode-go/mod-f2"' in res_env
    assert 'OPENCODE_MODEL_HEAVY_NAME="Heavy Model"' in res_env

    # GitHub Actions output with fallbacks and display names
    res_gh = format_select_github_output(tiers, fallbacks=fallbacks, names=names)
    assert "heavy=opencode-go/mod-h1" in res_gh
    assert "heavy_fallbacks=opencode-go/mod-h1,opencode-go/mod-h2" in res_gh
    assert "free_fallbacks=opencode-go/mod-f1,opencode-go/mod-f2" in res_gh
    assert "heavy_name=Heavy Model" in res_gh


def test_format_select_table_with_missing_and_varied_models():
    m1 = make_model(
        "model-inf",
        name="Model Inf",
        monthly_allowance=float("inf"),
        context=1000000,
    )
    m2 = make_model(
        "model-dollar",
        name="Model Dollar",
        monthly_allowance=60.0,
        output=0.50,
    )
    m3 = make_model("model-none", output=1.00)
    models = [m1, m2, m3]

    tiers = {
        "heavy": "opencode-go/model-dollar",
        "balanced": "opencode-go/model-inf",
        "light": "opencode-go/model-none",
        "free": "opencode-go/missing-model",
        "other": "",
    }
    table = format_select_table(tiers, models, plan="go")
    assert "Allowance (go)" in table
    assert "Model Name" in table
    assert "Model Dollar" in table
    assert "Model Inf" in table
    assert "Unlimited" in table
    assert "$60.00" in table
    assert "Free" in table
    assert "opencode-go/missing-model" in table
    assert "None" in table


def test_format_rank_table_pareto():
    m1 = make_model(
        "pareto-m1",
        rank=1,
        tier="heavy",
        bpe=0.952,
        aa_iq=75.5,
        composite_burn_pct=2.5,
        monthly_allowance=100.0,
        output=2.0,
        release_date="2026-10-01",
    )
    m2 = make_model("pareto-m2", monthly_allowance=float("inf"))
    m3 = make_model("pareto-m3", output=0.0)
    table = format_rank_table([m1, m2, m3])
    assert "Tier" in table
    assert "heavy" in table
    assert "BPE" in table
    assert "IQ" in table
    assert "Burn %" in table
    assert "0.952" in table
    assert "75.5" in table
    assert "2.5%" in table
    assert "Unlimited" in table
    assert "Free" in table
    assert "-" in table


def test_format_rank_json():
    m = make_model("json-m", monthly_allowance=40.0)
    stamps = {
        "generated_at": "2026-11-10T00:00:02Z",
        "opencode_fetched_at": "2026-11-10T00:00:00Z",
        "intelligence_fetched_at": None,
    }
    data = json.loads(format_rank_json([m], stamps))
    assert list(data) == [
        "generated_at",
        "opencode_fetched_at",
        "intelligence_fetched_at",
        "models",
    ]
    assert {key: data[key] for key in stamps} == stamps
    assert len(data["models"]) == 1
    assert data["models"][0]["id"] == "json-m"
    assert data["models"][0]["monthly_allowance"] == 40.0


def test_render_table_column_mismatch():
    headers = ["Col1", "Col2", "Col3"]
    # Row 1 has fewer columns (2 cols) -> padded with "-"
    # Row 2 has more columns (4 cols) -> truncated to 3 cols
    rows = [
        ["val1", "val2"],
        ["valA", "valB", "valC", "extraValD"],
    ]
    rendered = render_table(headers, rows)
    assert "Col1" in rendered
    assert "Col2" in rendered
    assert "Col3" in rendered
    assert "val1" in rendered
    assert "val2" in rendered
    assert "valC" in rendered
    assert "extraValD" not in rendered


def test_explain_tiers_and_table():
    m1 = make_model(
        "mod-1",
        name="Mod One",
        monthly_allowance=60.0,
        input=1.0,
        output=2.0,
        cache_read=0.1,
        context=200000,
        aa_iq=55.0,
        aa_coding=60.0,
        speed_tps=80.0,
        bpe=0.85,
        is_pareto=True,
        composite_burn_pct=4.2,
    )
    m2 = make_model("mod-2", monthly_allowance=float("inf"))
    models = [m1, m2]
    tiers = {
        "heavy": "opencode-go/mod-1",
        "free": "opencode-go/mod-2",
        "light": "opencode-go/mod-missing",
    }

    # Test explain_tiers
    expl = explain_tiers(tiers, models, SelectionCriteria(profile="engineering"))
    assert "heavy" in expl
    assert expl["heavy"]["model_id"] == "opencode-go/mod-1"
    assert expl["heavy"]["name"] == "Mod One"
    assert expl["heavy"]["monthly_allowance"] == 60.0
    assert expl["heavy"]["output_cost_per_1m"] == 2.0
    assert expl["heavy"]["turn_cost_usd"] > 0.0
    assert expl["heavy"]["quota_burn_pct"] == 4.2
    assert expl["heavy"]["aa_iq"] == 55.0
    assert expl["heavy"]["aa_coding"] == 60.0
    assert expl["heavy"]["speed_tps"] == 80.0
    assert expl["heavy"]["bpe"] == 0.85
    assert expl["heavy"]["is_pareto"] is True
    assert expl["heavy"]["context"] == 200000

    assert expl["free"]["monthly_allowance"] == "unlimited"
    assert expl["light"]["model_id"] == "opencode-go/mod-missing"
    assert expl["light"]["name"] == ""

    # Test format_select_table with explain=True
    tbl_explain = format_select_table(
        tiers, models, plan="go", explain=True, criteria=SelectionCriteria(profile="engineering")
    )
    assert "Model Name" in tbl_explain
    assert "Mod One" in tbl_explain
    assert "IQ" in tbl_explain
    assert "BPE" in tbl_explain
    assert "Burn %" in tbl_explain
    assert "Turn Cost" in tbl_explain
    assert "55.0" in tbl_explain
    assert "0.850" in tbl_explain
    assert "4.2%" in tbl_explain


def _sample_diff() -> SnapshotDiff:
    return SnapshotDiff(
        generated_at="2026-02-01T00:00:05Z",
        old_opencode_fetched_at="2026-01-01T00:00:00Z",
        new_opencode_fetched_at="2026-02-01T00:00:00Z",
        new_intelligence_fetched_at="2026-01-31T23:00:00Z",
        plan="go",
        added=["new-model"],
        removed=["old-model"],
        status_changes={"old-model": {"old": "active", "new": "deprecated"}},
        pricing_changes={
            "new-model": {
                "monthly_allowance": (None, 15.0),
                "output_cost": (1.0, 2.5),
            }
        },
        tier_changes={"heavy": {"old": "old-model", "new": "new-model"}},
        changes=[ModelChange(id="new-model", change_type="added")],
    )


def test_format_diff_json_and_table():
    diff = _sample_diff()

    parsed = json.loads(format_diff_json(diff))
    assert parsed["generated_at"] == "2026-02-01T00:00:05Z"
    assert parsed["old_opencode_fetched_at"] == "2026-01-01T00:00:00Z"
    assert parsed["new_opencode_fetched_at"] == "2026-02-01T00:00:00Z"
    assert parsed["new_intelligence_fetched_at"] == "2026-01-31T23:00:00Z"
    assert parsed["added"] == ["new-model"]
    assert parsed["removed"] == ["old-model"]
    assert parsed["tier_changes"]["heavy"]["new"] == "new-model"

    table = format_diff_table(diff)
    assert "Snapshot diff (plan: go)" in table
    assert "method:" not in table
    assert "Generated: 2026-02-01T00:00:05Z" in table
    assert "Intelligence data: 2026-01-31T23:00:00Z" in table
    assert "Intelligence data: -" in table
    assert "Added models:" in table
    assert "Removed models:" in table
    assert "Status changes:" in table
    assert "Pricing / allowance changes:" in table
    assert "Tier changes:" in table
    assert "new-model" in table
    assert "deprecated" in table
    assert "unlimited" not in table


def test_format_diff_table_no_changes():
    diff = SnapshotDiff(
        old_opencode_fetched_at="2026-01-01T00:00:00Z",
        new_opencode_fetched_at="2026-01-01T00:00:00Z",
        plan="go",
    )
    assert "No catalog or tier changes detected." in format_diff_table(diff)


def test_format_diff_value():
    assert _format_diff_value(None) == "-"
    assert _format_diff_value(1.0) == "1"
    assert _format_diff_value(2.5) == "2.5"
    assert _format_diff_value("unlimited") == "unlimited"
    assert _format_diff_value([]) == "none"
    mult_list = [{"factor": 2.0, "when": {"date": {"gte": "2026-12-01"}}}]
    assert _format_diff_value(mult_list) == 'x2 when {"date": {"gte": "2026-12-01"}}'


def test_format_diff_table_infinite_allowance():
    diff = SnapshotDiff(
        plan="go",
        pricing_changes={"mod": {"monthly_allowance": ("unlimited", 15.0)}},
        tier_changes={"free": {"old": "", "new": "opencode-go/mod"}},
    )
    table = format_diff_table(diff)
    assert "None" in table
    assert "unlimited" in table


def test_format_rank_table_requests_and_privacy_columns():
    from opencode_go_model_optimizer.ingest.models import Privacy, RequestEstimate

    m1 = make_model("m1", rank=1, privacy=Privacy(zdr=True))
    m1.request_estimate = RequestEstimate(per_5h=100.0, per_week=500.0, per_month=2000.0)
    m2 = make_model("m2", rank=2)
    table = format_rank_table([m1, m2])
    assert "Req/month" in table
    assert "Privacy" in table
    assert "2,000" in table
    assert "ZDR" in table
    assert "-" in table


def test_explain_tiers_next_change_none():
    from datetime import UTC, datetime

    from opencode_go_model_optimizer.ingest.models import PriceMultiplier

    past_mult = PriceMultiplier(factor=1.5, when={"date": {"lt": "2020-01-01"}})
    m = make_model(
        "m1",
        tier="heavy",
        multipliers=[past_mult],
    )
    m.price_multiplier = 1.0
    criteria = SelectionCriteria(at=datetime(2026, 11, 10, tzinfo=UTC))
    expl = explain_tiers({"heavy": "m1"}, [m], criteria=criteria)
    assert "next_price_change" not in expl["heavy"]


def test_formatters_package_all():
    expected_exports = {
        "render_table": render_table,
        "settings_payload": settings_payload,
        "explain_tiers": explain_tiers,
        "tier_display_names": tier_display_names,
        "format_select_json": format_select_json,
        "format_select_compact": format_select_compact,
        "format_select_env": format_select_env,
        "format_select_github_output": format_select_github_output,
        "format_select_table": format_select_table,
        "format_rank_json": format_rank_json,
        "format_rank_table": format_rank_table,
        "format_diff_json": format_diff_json,
        "format_diff_table": format_diff_table,
    }
    for public_name, symbol in expected_exports.items():
        assert public_name in formatters.__all__
        assert getattr(formatters, public_name) is symbol
    assert _format_diff_value(None) == "-"
    assert formatters.format_select_compact({"heavy": "opencode-go/a"}) == "heavy opencode-go/a"


def test_append_column_and_render_table():
    headers = ["A", "B"]
    rows = [["1", "2"], ["3", "4"]]
    _append_column(headers, rows, "C", ["5", "6"])
    assert headers == ["A", "B", "C"]
    assert rows == [["1", "2", "5"], ["3", "4", "6"]]
    rendered = render_table(headers, rows)
    assert "| A | B | C |" in rendered
    assert "| 3 | 4 | 6 |" in rendered

    with pytest.raises(ValueError):
        _append_column(headers, rows, "D", ["only-one"])


def test_format_select_table_explain_multiplier_and_missing_padding():
    future_mult = PriceMultiplier(factor=2.0, when={"date": {"gte": "2026-12-01"}})
    m1 = make_model(
        "mod-mult",
        name="Mod Mult",
        monthly_allowance=60.0,
        input=1.0,
        output=2.0,
        context=128000,
        aa_iq=80.0,
        bpe=1.2,
        composite_burn_pct=12.5,
        multipliers=[future_mult],
    )
    m1.price_multiplier = 1.0
    m2 = make_model(
        "mod-plain",
        name="Mod Plain",
        monthly_allowance=30.0,
        input=0.5,
        output=1.0,
    )
    tiers = {
        "heavy": "opencode-go/mod-mult",
        "balanced": "opencode-go/mod-plain",
        "light": "opencode-go/missing",
        "free": "",
    }
    criteria = SelectionCriteria(at=datetime(2026, 11, 10, tzinfo=UTC))
    table = format_select_table(tiers, [m1, m2], plan="go", explain=True, criteria=criteria)

    data_rows = [line for line in table.splitlines() if line.startswith("| ")]
    # Header + 4 tier rows, every row has 11 pipe-separated columns (12 pipes)
    assert len(data_rows) == 5
    for line in data_rows:
        assert line.count("|") == 12
    assert "Price x" in data_rows[0]
    assert "x1 (-> x2 @ 2026-12-01T00:00:00Z)" in data_rows[1]
    assert "| light" in data_rows[3] and "opencode-go/missing" in data_rows[3]
    assert "| free" in data_rows[4] and "| None " in data_rows[4]


def test_format_rank_table_optional_columns_and_empty():
    m1 = make_model(
        "rank-1",
        rank=1,
        tier="heavy",
        bpe=1.1,
        aa_iq=85.0,
        composite_burn_pct=15.0,
        monthly_allowance=60.0,
        output=2.0,
        release_date="2026-10-01",
        context=200000,
        privacy=Privacy(zdr=True, trains_on_data=False),
    )
    m1.request_estimate = RequestEstimate(per_5h=50.0, per_week=200.0, per_month=900.0)
    m1.price_multiplier = 1.5
    m2 = make_model(
        "rank-2",
        rank=2,
        status="preview",
        privacy=Privacy(
            retention_days=30,
            trains_on_data=True,
            requires_global_region=True,
            limited_regions=True,
        ),
    )

    tbl = format_rank_table([m1, m2])
    assert "Req/month" in tbl
    assert "Privacy" in tbl
    assert "Price x" in tbl
    assert "900" in tbl
    assert "ZDR" in tbl
    assert "30d,train,global,limited" in tbl
    assert "x1.5" in tbl

    empty_tbl = format_rank_table([])
    assert "Rank" in empty_tbl
    assert "BPE" in empty_tbl
    assert "Price x" not in empty_tbl


def test_settings_payload_and_diff_privacy_changes():
    criteria = SelectionCriteria(
        top_n=2,
        profile="engineering",
        skip_models={"b", "a"},
        preferred_tiers={"heavy": "m1"},
        token_mix=(1000, 500, 200),
        weights=(0.6, 0.3, 0.1),
        at=datetime(2026, 11, 10, 12, 0, tzinfo=UTC),
    )
    payload = settings_payload(criteria)
    assert payload["skip"] == ["a", "b"]
    assert payload["prefer"] == {"heavy": "m1"}
    assert payload["tokens"] == [1000, 500, 200]
    assert payload["weights"] == [0.6, 0.3, 0.1]
    assert payload["at"] == "2026-11-10T12:00:00Z"

    diff = SnapshotDiff(
        plan="go",
        privacy_changes={"mod": {"zdr": (False, True)}},
        capability_changes={"mod": {"context": (128000, 256000)}},
    )
    tbl = format_diff_table(diff)
    assert "Capability / benchmark changes:" in tbl
    assert "Privacy / region changes:" in tbl
    assert "256000" in tbl


def test_markdown_shared_helpers():
    assert is_number(1)
    assert is_number(1.5)
    assert not is_number(True)
    assert not is_number("1")
    assert not is_number(None)

    assert fence_for("plain text") == "```"
    assert fence_for("contains ``` backticks") == "````"

    assert sanitize_mermaid_id("go-plus/model.v1", prefix="T_") == "T_go_plus_model_v1"

    assert render_mermaid_flowchart([]) == []
    flow = render_mermaid_flowchart(
        [("Root", 'Plan "go"')],
        [("Root", "T_heavy", 'heavy: "m1"'), ("T_heavy", "T_fb")],
    )
    assert flow == [
        "```mermaid",
        "flowchart LR",
        "    Root[\"Plan 'go'\"]",
        "    Root --> T_heavy[\"heavy: 'm1'\"]",
        "    T_heavy --> T_fb",
        "```",
    ]

    assert render_details_block("Summary", "   \n  ") == []
    details = render_details_block(
        "<code>cmd</code> output",
        "line 1\n```nested```\nline 2\n",
        open_by_default=True,
    )
    assert details == [
        "<details open>",
        "<summary><code>cmd</code> output</summary>",
        "",
        "````text",
        "line 1\n```nested```\nline 2",
        "````",
        "",
        "</details>",
    ]

    assert format_multiplier(None) == "-"
    assert format_multiplier(1.5) == "x1.5"
    assert (
        format_multiplier(1.0, {"at": "2026-12-01T00:00+00:00", "multiplier": 2.0})
        == "x1 (-> x2 @ 2026-12-01T00:00+00:00)"
    )
