"""Tests for opencode-go-model-optimizer CLI."""

import argparse
import json
import math
import runpy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from opencode_go_model_optimizer.cli import (
    LoadedSnapshot,
    SnapshotUnavailableError,
    _aa_cache_ttl,
    _age,
    _load_or_fetch_snapshot,
    _parse_preferred_tiers,
    _prepare_selection_context,
    main,
    parse_args,
)
from opencode_go_model_optimizer.cli_parser import _parse_weights
from opencode_go_model_optimizer.ingest.catalogue import parse_catalogue_http
from opencode_go_model_optimizer.ingest.models import (
    NormalizedModel,
    Snapshot,
    SnapshotMetadata,
    effective_plan,
)
from opencode_go_model_optimizer.ingest.snapshot import (
    get_cache_snapshot_path,
    load_snapshot,
    plan_models,
    save_cached_snapshot,
    save_snapshot,
)
from tests.conftest import CATALOGUE_HTTP_DATA, FIXTURES_DIR, create_temp_snapshot
from tests.factories import make_model


@pytest.fixture
def go_only_snapshot(tmp_path: Path) -> Path:
    snap = Snapshot(
        opencode_fetched_at="2026-01-01T00:00:00Z",
        plan="go",
        models=[
            NormalizedModel(
                id="paid",
                cost={"input": 1.0, "output": 2.0, "cache_read": 0.5},
                limit={"context": 128000, "output": 8192},
                plan_allowances={"go": 15.0},
                aa_iq=60.0,
                aa_engineering=55.0,
            )
        ],
    )
    path = tmp_path / "go_only.json"
    save_snapshot(snap, path)
    return path


def test_parse_args_select():
    args = parse_args(
        [
            "select",
            "--format",
            "env",
            "--cache-ttl",
            "300",
            "--skip",
            "model-a",
            "--skip",
            "model-b",
            "--prefer",
            "heavy=zeta-pro",
            "--min-context",
            "128000",
            "--profile",
            "engineering",
            "--explain",
        ]
    )
    assert args.command == "select"
    assert args.format == "env"
    assert args.cache_ttl == 300
    assert args.skip == ["model-a", "model-b"]
    assert args.prefer == ["heavy=zeta-pro"]
    assert args.min_context == 128000
    assert args.profile == "engineering"
    assert args.explain is True


def test_parse_args_select_plan_defaults_to_all():
    assert parse_args(["select"]).plan is None
    assert parse_args(["select", "--plan", "go"]).plan == "go"
    # Other commands keep the single-plan default.
    assert parse_args(["rank"]).plan == "go"
    assert parse_args(["fetch"]).plan == "go"
    assert parse_args(["diff", "--old", "old.json"]).plan == "go"


def test_parse_args_rank():
    args = parse_args(
        [
            "rank",
            "--format",
            "json",
            "--cache-ttl",
            "600",
            "--skip",
            "model-c",
            "--min-context",
            "200000",
            "--profile",
            "fast",
        ]
    )
    assert args.command == "rank"
    assert args.cache_ttl == 600
    assert args.skip == ["model-c"]
    assert args.min_context == 200000
    assert args.profile == "fast"


def test_prepare_selection_context_uses_aa_enabled_snapshot(tmp_path):
    snap_path = create_temp_snapshot(tmp_path)
    args = parse_args(["select", "--snapshot", str(snap_path), "--plan", "go-plus"])

    loaded, models, plan, _ = _prepare_selection_context(args)

    assert loaded.source == "file"
    assert plan == "go-plus"
    assert any(m.aa_iq is not None for m in models if not m.is_zero_cost)


def test_parse_preferred_tiers_helper():
    assert _parse_preferred_tiers(None) == {}
    assert _parse_preferred_tiers([]) == {}

    parsed = _parse_preferred_tiers(
        [
            "heavy=zeta-pro",
            "balanced = beta-flash ",
            "invalid_format",
            "=no_key",
            "no_val=",
        ]
    )
    assert parsed == {
        "heavy": "zeta-pro",
        "balanced": "beta-flash",
    }


def test_main_no_args(capsys):
    rc = main([])
    assert rc == 0
    captured = capsys.readouterr()
    assert "use --help" in captured.err


def test_cli_select_json(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--format", "json", "--snapshot", str(snap_path)])
    assert rc == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert "tiers" in data
    assert data["plan"] == "go"
    assert data["tiers"]["heavy"] == "opencode-go/india-4"
    assert data["tiers"]["balanced"] == "opencode-go/tango-free"
    assert data["tiers"]["light"] == "opencode-go/tango-free"
    assert data["tiers"]["free"] == "opencode-go/sierra-free"
    assert data["names"]["heavy"] == "India 4"
    assert data["names"]["balanced"] == "Tango Free"
    assert data["names"]["light"] == "Tango Free"
    assert data["names"]["free"] == "Sierra Free"
    assert "excluded" not in data
    assert "profiles" not in data["plans"]["go"]


def test_cli_select_all_profiles_json(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--format", "json", "--all-profiles", "--snapshot", str(snap_path)])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert list(data["profiles"]) == ["general", "engineering", "fast"]
    assert data["tiers"] == data["plans"]["go"]["tiers"]
    assert data["tiers"] == data["plans"]["go"]["profiles"]["general"]["tiers"]
    for profile in ("general", "engineering", "fast"):
        entry = data["plans"]["go"]["profiles"][profile]
        assert entry["settings"]["profile"] == profile
        assert entry["plan"] == "go"
        assert "excluded" not in entry
    assert data["plans"]["go-plus"]["profiles"]["fast"]["settings"]["profile"] == "fast"
    assert "profiles" not in data["plans"]["go"]["profiles"]["engineering"]


def test_cli_select_all_profiles_single_plan(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(
        [
            "select",
            "--plan",
            "go",
            "--format",
            "json",
            "--all-profiles",
            "--snapshot",
            str(snap_path),
        ]
    )
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert "plans" not in data
    assert data["profiles"]["engineering"]["settings"]["profile"] == "engineering"
    assert data["tiers"] == data["profiles"]["general"]["tiers"]


def test_cli_select_all_profiles_table_sections(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--format", "table", "--all-profiles", "--snapshot", str(snap_path)])
    assert rc == 0
    out = capsys.readouterr().out
    for profile in ("general", "engineering", "fast"):
        assert f"Profile: {profile}" in out


def test_cli_select_all_profiles_rejects_env(tmp_path):
    snap_path = create_temp_snapshot(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        main(["select", "--format", "env", "--all-profiles", "--snapshot", str(snap_path)])
    assert excinfo.value.code == 2


def test_cli_select_table(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--format", "table", "--snapshot", str(snap_path)])
    assert rc == 0
    captured = capsys.readouterr()
    assert "Tier" in captured.out
    assert "Model Name" in captured.out
    assert "heavy" in captured.out
    assert "opencode-go/india-4" in captured.out
    assert "India 4" in captured.out


def test_cli_select_env_and_github_output(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)

    # --format env
    rc = main(["select", "--plan", "go", "--format", "env", "--snapshot", str(snap_path)])
    assert rc == 0
    env_out = capsys.readouterr().out
    assert 'OPENCODE_MODEL_HEAVY="opencode-go/india-4"' in env_out
    assert 'OPENCODE_MODEL_FREE="opencode-go/sierra-free"' in env_out
    assert 'OPENCODE_MODEL_HEAVY_NAME="India 4"' in env_out
    assert 'OPENCODE_MODEL_FREE_NAME="Sierra Free"' in env_out

    # --format github-output
    rc = main(["select", "--plan", "go", "--format", "github-output", "--snapshot", str(snap_path)])
    assert rc == 0
    gh_out = capsys.readouterr().out
    assert "heavy=opencode-go/india-4" in gh_out
    assert "free=opencode-go/sierra-free" in gh_out
    assert "heavy_name=India 4" in gh_out
    assert "free_name=Sierra Free" in gh_out


def test_cli_select_all_plans_json_by_default(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--format", "json", "--snapshot", str(snap_path), "--top-n", "2"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema_version"] == 1
    assert data["plan"] == "go"
    assert list(data["plans"]) == ["go", "go-plus", "go-teams"]
    for plan, payload in data["plans"].items():
        assert payload["plan"] == plan
        assert set(payload["tiers"]) == {"heavy", "balanced", "light", "free"}
        assert set(payload["fallbacks"]) == {"heavy", "balanced", "light", "free"}
        assert "explanations" not in payload
        assert "excluded" not in payload
    # The top-level block mirrors the primary plan for compatibility.
    assert data["tiers"] == data["plans"]["go"]["tiers"]
    assert data["fallbacks"] == data["plans"]["go"]["fallbacks"]


def test_cli_select_all_plans_uses_plan_specific_allowances(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--format", "json", "--snapshot", str(snap_path), "--explain"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    allowances = {
        plan: payload["explanations"]["heavy"]["monthly_allowance"]
        for plan, payload in data["plans"].items()
    }
    assert allowances == {"go": 15.0, "go-plus": 60.0, "go-teams": 20.0}


def test_cli_select_all_plans_env_and_github_output(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)

    rc = main(["select", "--format", "env", "--snapshot", str(snap_path), "--top-n", "2"])
    assert rc == 0
    env_out = capsys.readouterr().out
    assert 'OPENCODE_MODEL_PLANS="go,go-plus,go-teams"' in env_out
    assert 'OPENCODE_MODEL_GO_HEAVY="opencode-go/india-4"' in env_out
    assert 'OPENCODE_MODEL_GO_PLUS_HEAVY="opencode-go/india-4"' in env_out
    assert 'OPENCODE_MODEL_GO_TEAMS_HEAVY_NAME="India 4"' in env_out
    assert "OPENCODE_MODEL_GO_HEAVY_FALLBACKS=" in env_out
    assert "OPENCODE_MODEL_GO_PLUS_HEAVY_FALLBACKS=" in env_out

    rc = main(["select", "--format", "github-output", "--snapshot", str(snap_path), "--top-n", "2"])
    assert rc == 0
    gh_out = capsys.readouterr().out
    assert "plans=go,go-plus,go-teams" in gh_out
    assert "go_heavy=opencode-go/india-4" in gh_out
    assert "go_plus_heavy=opencode-go/india-4" in gh_out
    assert "go_teams_heavy_name=India 4" in gh_out
    assert "go_heavy_fallbacks=" in gh_out


def test_cli_select_filters_and_overrides(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)

    # Test --skip, --prefer, --min-context
    rc = main(
        [
            "select",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "--skip",
            "opencode-go/india-4",
            "--prefer",
            "heavy=opencode-go/lima-argon",
            "--min-context",
            "100000",
        ]
    )
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["tiers"]["heavy"] == "opencode-go/lima-argon"
    assert data["names"]["heavy"] == "Lima Argon"
    assert data["tiers"]["free"] == "opencode-go/sierra-free"


def test_select_json_includes_settings(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(
        [
            "select",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "--allow-global-region",
            "--allow-free-training",
            "--max-retention-days",
            "30",
            "--require-zdr",
            "--min-context",
            "1000",
        ]
    )
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    settings = data["settings"]
    assert settings["allow_global_region"] is True
    assert settings["allow_paid_training"] is False
    assert settings["allow_free_training"] is True
    assert settings["max_retention_days"] == 30
    assert settings["require_zdr"] is True
    assert settings["min_context"] == 1000


def test_cli_rank_filters(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)

    rc = main(
        [
            "rank",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "--skip",
            "india-4",
            "--min-context",
            "120000",
        ]
    )
    assert rc == 0
    models = json.loads(capsys.readouterr().out)["models"]
    assert all(m["id"] != "india-4" for m in models)
    assert all(m["limit"]["context"] >= 120000 for m in models)
    free_models = [m for m in models if m.get("tier") == "free"]
    assert len(free_models) == 1
    assert free_models[0]["id"] == "sierra-free"


def test_cli_select_plan_switch(tmp_path):
    mdx_text = (FIXTURES_DIR / "go_docs.mdx").read_text(encoding="utf-8")
    out_snap_go = tmp_path / "snap_go.json"
    out_snap_plus = tmp_path / "snap_plus.json"

    with (
        patch(
            "opencode_go_model_optimizer.ingest.snapshot.fetch_catalogue",
            return_value=parse_catalogue_http(CATALOGUE_HTTP_DATA),
        ),
        patch("opencode_go_model_optimizer.ingest.snapshot.fetch_docs_mdx", return_value=mdx_text),
        patch("opencode_go_model_optimizer.ingest.snapshot.fetch_models_dev", return_value={}),
    ):
        main(["fetch", "--plan", "go", "--out", str(out_snap_go)])
        main(["fetch", "--plan", "go-plus", "--out", str(out_snap_plus)])

    snap_go = json.loads(out_snap_go.read_text(encoding="utf-8"))
    snap_plus = json.loads(out_snap_plus.read_text(encoding="utf-8"))

    assert snap_go["plan"] == "go"
    assert snap_plus["plan"] == "go-plus"

    # Gamma-Flash allowance is $50 under go, but $180 under go-plus in the fixture
    gamma_go = next(m for m in snap_go["models"] if m["id"] == "gamma-flash")
    gamma_plus = next(m for m in snap_plus["models"] if m["id"] == "gamma-flash")
    assert gamma_go["monthly_allowance"] == 50.0
    assert gamma_plus["monthly_allowance"] == 180.0


def test_cli_select_compact(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--plan", "go", "--format", "compact", "--snapshot", str(snap_path)])
    assert rc == 0
    captured = capsys.readouterr()
    lines = captured.out.strip().splitlines()
    assert "heavy opencode-go/india-4 India 4" in lines
    assert "balanced opencode-go/tango-free Tango Free" in lines
    assert "light opencode-go/tango-free Tango Free" in lines
    assert "free opencode-go/sierra-free Sierra Free" in lines

    # The default (all plans) prefixes each line with its plan.
    rc = main(["select", "--format", "compact", "--snapshot", str(snap_path)])
    assert rc == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert "go heavy opencode-go/india-4 India 4" in lines
    assert "go-plus heavy opencode-go/india-4 India 4" in lines
    assert "go-teams free opencode-go/sierra-free Sierra Free" in lines


def test_cli_select_profile_and_explain(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)

    # --explain with JSON format
    rc = main(
        [
            "select",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "--profile",
            "fast",
            "--explain",
        ]
    )
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["settings"]["profile"] == "fast"
    assert "profile" not in data
    assert "explanations" in data
    assert "heavy" in data["explanations"]
    assert data["explanations"]["heavy"]["model_id"] == "opencode-go/tango-free"
    assert data["explanations"]["heavy"]["name"] == "Tango Free"
    assert "turn_cost_usd" in data["explanations"]["heavy"]
    assert data["excluded"] == [
        {
            "model_id": "opencode-go/delta-contributor",
            "reasons": ["paid model trains on request data (enable --allow-paid-training)"],
        },
        {
            "model_id": "opencode-go/delta-plus-contributor",
            "reasons": ["paid model trains on request data (enable --allow-paid-training)"],
        },
        {
            "model_id": "opencode-go/echo-decision",
            "reasons": ["not a text model (type 'decision')"],
        },
        {
            "model_id": "opencode-go/golf-3",
            "reasons": ["no Artificial Analysis benchmark for Pareto paid tiers"],
        },
        {
            "model_id": "opencode-go/juliet-3.7-plus",
            "reasons": ["no Artificial Analysis benchmark for Pareto paid tiers"],
        },
        {
            "model_id": "opencode-go/juliet-embedding",
            "reasons": ["not a text model (type 'embedding')"],
        },
        {
            "model_id": "opencode-go/kilo-free",
            "reasons": ["free model trains on request data (enable --allow-free-training)"],
        },
        {
            "model_id": "opencode-go/lima-decision",
            "reasons": ["not a text model (type 'decision')"],
        },
        {
            "model_id": "opencode-go/lima-embedding",
            "reasons": ["not a text model (type 'embedding')"],
        },
        {
            "model_id": "opencode-go/november-2.5",
            "reasons": ["requires Global workspace region (enable --allow-global-region)"],
        },
        {
            "model_id": "opencode-go/papa-1.14",
            "reasons": ["not a text model (type 'decision')"],
        },
        {
            "model_id": "opencode-go/quebec-embedding",
            "reasons": ["not a text model (type 'embedding')"],
        },
        {
            "model_id": "opencode-go/romeo-contributor",
            "reasons": ["free model trains on request data (enable --allow-free-training)"],
        },
    ]

    # --explain with table format
    rc = main(
        [
            "select",
            "--format",
            "table",
            "--snapshot",
            str(snap_path),
            "--explain",
        ]
    )
    assert rc == 0
    tbl_out = capsys.readouterr().out
    assert "Model Name" in tbl_out
    assert "Tango Free" in tbl_out
    assert "IQ" in tbl_out
    assert "Turn Cost" in tbl_out
    assert "Burn %" in tbl_out
    assert "BPE" in tbl_out


def test_cli_multiplan_offline_snapshot(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    snap = Snapshot.model_validate_json(snap_path.read_text(encoding="utf-8"))

    # Add plan_allowances to India 4
    for m in snap.models:
        if m.id == "india-4":
            m.plan_allowances = {"go": 60.0, "go-plus": 250.0}
    save_snapshot(snap, snap_path)

    # Run select with --plan go-plus on offline snapshot
    rc = main(
        [
            "select",
            "--format",
            "table",
            "--snapshot",
            str(snap_path),
            "--plan",
            "go-plus",
            "--prefer",
            "heavy=opencode-go/india-4",
        ]
    )
    assert rc == 0
    table_out = capsys.readouterr().out
    assert "$250.00" in table_out

    # JSON format should report effective plan 'go-plus'
    rc_json = main(
        [
            "select",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "--plan",
            "go-plus",
        ]
    )
    assert rc_json == 0
    json_out = json.loads(capsys.readouterr().out)
    assert json_out["plan"] == "go-plus"


def test_cli_select_plan_fallback_reapplies_effective_plan(go_only_snapshot, capsys):
    args = [
        "select",
        "--snapshot",
        str(go_only_snapshot),
        "--format",
        "json",
    ]
    assert main([*args, "--plan", "go-plus"]) == 0
    fallback = json.loads(capsys.readouterr().out)
    assert main([*args, "--plan", "go"]) == 0
    direct = json.loads(capsys.readouterr().out)

    assert fallback["plan"] == direct["plan"] == "go"
    assert fallback["tiers"] == direct["tiers"]
    assert fallback["tiers"]["heavy"] == "opencode-go/paid"


def test_cli_rank_plan_fallback_reapplies_effective_plan(go_only_snapshot, capsys):
    args = [
        "rank",
        "--snapshot",
        str(go_only_snapshot),
        "--format",
        "json",
    ]
    assert main([*args, "--plan", "go-plus"]) == 0
    fallback = json.loads(capsys.readouterr().out)
    assert main([*args, "--plan", "go"]) == 0
    direct = json.loads(capsys.readouterr().out)

    assert fallback["models"] == direct["models"]
    assert fallback["opencode_fetched_at"] == direct["opencode_fetched_at"]
    assert fallback["models"][0]["monthly_allowance"] == 15.0
    assert fallback["models"][0]["tier"] == "heavy"


def test_cli_select_output_file(tmp_path):
    snap_path = create_temp_snapshot(tmp_path)
    out_file = tmp_path / "selected.json"
    rc = main(["select", "--format", "json", "--snapshot", str(snap_path), "-o", str(out_file)])
    assert rc == 0
    assert out_file.exists()
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert "tiers" in data


def test_cli_rank_table(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["rank", "--format", "table", "--snapshot", str(snap_path)])
    assert rc == 0
    captured = capsys.readouterr()
    assert "Rank" in captured.out
    assert "alpha-flash" in captured.out


def test_cli_rank_json(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["rank", "--format", "json", "--snapshot", str(snap_path)])
    assert rc == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert isinstance(data, dict)
    assert data["generated_at"].endswith("Z")
    assert len(data["models"]) > 0


def test_cli_fetch(tmp_path):
    mdx_text = (FIXTURES_DIR / "go_docs.mdx").read_text(encoding="utf-8")
    out_snap = tmp_path / "fetched_snapshot.json"

    with (
        patch(
            "opencode_go_model_optimizer.ingest.snapshot.fetch_catalogue",
            return_value=parse_catalogue_http(CATALOGUE_HTTP_DATA),
        ),
        patch("opencode_go_model_optimizer.ingest.snapshot.fetch_docs_mdx", return_value=mdx_text),
        patch("opencode_go_model_optimizer.ingest.snapshot.fetch_models_dev", return_value={}),
    ):
        rc = main(["fetch", "--out", str(out_snap)])
        assert rc == 0
        assert out_snap.exists()
        data = json.loads(out_snap.read_text(encoding="utf-8"))
        assert data["schema_version"] == 4
        assert len(data["models"]) == 14


def test_load_or_fetch_snapshot_cache_and_plan_models(tmp_path):
    dummy_snap = Snapshot(
        schema_version=4,
        opencode_fetched_at="2026-01-01T00:00:00Z",
        plan="go-plus",
        models=[make_model("m1")],
        metadata=SnapshotMetadata(),
    )
    # Cache miss when cache_ttl > 0 -> fetches and saves cache
    with (
        patch("opencode_go_model_optimizer.cli.load_cached_snapshot", return_value=None),
        patch("opencode_go_model_optimizer.cli.fetch_and_build_snapshot", return_value=dummy_snap),
        patch("opencode_go_model_optimizer.cli.save_cached_snapshot") as mock_save,
    ):
        loaded = _load_or_fetch_snapshot(plan="go-plus", cache_ttl=3600)
        models = plan_models(loaded.snapshot.models, loaded.snapshot.plan)
        assert len(models) == 1
        mock_save.assert_called_once_with(dummy_snap)

    # Snapshot provided with plan_allowances for requested plan
    snap_multi = Snapshot(
        schema_version=4,
        opencode_fetched_at="2026-01-01T00:00:00Z",
        plan="go",
        models=[make_model("m1", plan_allowances={"go-plus": 60.0})],
        metadata=SnapshotMetadata(),
    )
    multi_path = tmp_path / "snap_multi.json"
    save_snapshot(snap_multi, multi_path)
    loaded = _load_or_fetch_snapshot(str(multi_path), plan="go-plus")
    plan = effective_plan(loaded.snapshot.plan, "go-plus", loaded.snapshot.models)
    models = plan_models(loaded.snapshot.models, plan)
    assert plan == "go-plus"

    # Live fetch fails with a network error: the consumer cache (any age) is used
    stale_with_allowances = Snapshot(
        schema_version=4,
        opencode_fetched_at="2026-01-01T00:00:00Z",
        plan="go",
        models=[make_model("cached1", plan_allowances={"go-plus": 100.0})],
        metadata=SnapshotMetadata(),
    )
    with (
        patch(
            "opencode_go_model_optimizer.cli.fetch_and_build_snapshot",
            side_effect=httpx.ConnectError("Connection failed"),
        ),
        patch(
            "opencode_go_model_optimizer.cli.load_cached_snapshot",
            return_value=stale_with_allowances,
        ) as mock_stale,
    ):
        loaded = _load_or_fetch_snapshot(plan="go-plus")
        plan = effective_plan(loaded.snapshot.plan, "go-plus", loaded.snapshot.models)
        models = plan_models(loaded.snapshot.models, plan)
        assert plan == "go-plus"
        assert models[0].monthly_allowance == 100.0
        mock_stale.assert_called_once_with(plan="go-plus", ttl_seconds=math.inf)

    # Live fetch fails and there is no cache -> clear error pointing at --snapshot / fetch
    with (
        patch(
            "opencode_go_model_optimizer.cli.fetch_and_build_snapshot",
            side_effect=httpx.ConnectError("Connection failed"),
        ),
        patch("opencode_go_model_optimizer.cli.load_cached_snapshot", return_value=None),
        pytest.raises(SnapshotUnavailableError, match=r"--snapshot FILE.*'fetch'"),
    ):
        _load_or_fetch_snapshot()


def test_handle_rank_formats_and_output_file(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)

    # --format table is the default and can be explicit.
    rc = main(["rank", "--format", "table", "--snapshot", str(snap_path)])
    assert rc == 0
    cap_table = capsys.readouterr()
    assert "Rank" in cap_table.out
    assert "Model ID" in cap_table.out
    assert "BPE" in cap_table.out
    assert "IQ" in cap_table.out
    assert cap_table.err == ""

    rc = main(["rank", "--format", "json", "--snapshot", str(snap_path)])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert isinstance(data, dict)
    assert len(data["models"]) > 0

    out_file = tmp_path / "rank.json"
    rc = main(
        [
            "rank",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "-o",
            str(out_file),
        ]
    )
    assert rc == 0
    assert out_file.exists()
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert "models" in data


def test_main_unhandled_command():
    with patch("opencode_go_model_optimizer.cli.parse_args") as mock_parse:
        import argparse

        mock_parse.return_value = argparse.Namespace(command="unhandled_cmd")
        assert main(["unhandled_cmd"]) == 0


def test_main_module_execution():
    with patch("sys.argv", ["opencode-go-model-optimizer"]), patch.dict("sys.modules"):
        import sys

        sys.modules.pop("opencode_go_model_optimizer.cli", None)
        with pytest.raises(SystemExit) as exc_info:
            runpy.run_module("opencode_go_model_optimizer.cli", run_name="__main__")
        assert exc_info.value.code == 0


def test_cli_top_n_and_output_guardrails(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)

    # select with --top-n 3 --format json
    rc = main(
        [
            "select",
            "--plan",
            "go",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "--top-n",
            "3",
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert "fallbacks" in out
    assert set(out["fallbacks"].keys()) == {"heavy", "balanced", "light", "free"}

    # select with --top-n 2 --format env
    rc_env = main(
        [
            "select",
            "--plan",
            "go",
            "--format",
            "env",
            "--snapshot",
            str(snap_path),
            "--top-n",
            "2",
        ]
    )
    assert rc_env == 0
    env_out = capsys.readouterr().out
    assert "OPENCODE_MODEL_HEAVY_FALLBACKS=" in env_out

    # select with --top-n 2 --format github-output
    rc_gh = main(
        [
            "select",
            "--plan",
            "go",
            "--format",
            "github-output",
            "--snapshot",
            str(snap_path),
            "--top-n",
            "2",
        ]
    )
    assert rc_gh == 0
    gh_out = capsys.readouterr().out
    assert "heavy_fallbacks=" in gh_out

    # select with --min-output and --max-output-cost
    rc_caps = main(
        [
            "select",
            "--snapshot",
            str(snap_path),
            "--min-output",
            "4000",
            "--max-output-cost",
            "10.0",
        ]
    )
    assert rc_caps == 0

    # rank with --min-output and --max-output-cost
    rc_rank_caps = main(
        [
            "rank",
            "--snapshot",
            str(snap_path),
            "--min-output",
            "4000",
            "--max-output-cost",
            "10.0",
        ]
    )
    assert rc_rank_caps == 0


def test_parse_select_rank_new_options():
    select_args = parse_args(
        [
            "select",
            "--max-burn",
            "2.5",
            "--weights",
            "0.5,0.5",
        ]
    )
    assert select_args.max_burn == 2.5
    assert select_args.weights == (0.5, 0.5)

    rank_args = parse_args(
        [
            "rank",
            "--max-burn",
            "1",
            "--weights",
            "1,0",
        ]
    )
    assert rank_args.max_burn == 1.0
    assert rank_args.weights == (1.0, 0.0)


def test_parse_helpers_reject_invalid_values():
    with pytest.raises(argparse.ArgumentTypeError):
        _parse_weights("a,2")
    with pytest.raises(argparse.ArgumentTypeError):
        _parse_weights("1")


def test_cli_custom_weights_and_max_burn(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)

    rc_json = main(
        [
            "select",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "--explain",
            "--weights",
            "0.5,0.5",
        ]
    )
    assert rc_json == 0
    data = json.loads(capsys.readouterr().out)
    assert "explanations" in data

    rc_table = main(
        [
            "select",
            "--format",
            "table",
            "--snapshot",
            str(snap_path),
            "--explain",
            "--weights",
            "0.5,0.5",
        ]
    )
    assert rc_table == 0
    assert "Burn %" in capsys.readouterr().out

    rc_rank = main(
        [
            "rank",
            "--format",
            "json",
            "--snapshot",
            str(snap_path),
            "--weights",
            "0.5,0.5",
        ]
    )
    assert rc_rank == 0
    assert capsys.readouterr().out

    rc_rank_empty = main(
        [
            "rank",
            "--snapshot",
            str(snap_path),
            "--max-burn",
            "0",
        ]
    )
    # --max-burn 0 keeps only zero-burn (free) models, which are benchmarked here.
    assert rc_rank_empty == 0
    out = capsys.readouterr().out
    assert "tango-free" in out


def test_cli_diff_table_json_and_exit_codes(tmp_path, capsys):
    old_path = create_temp_snapshot(tmp_path)
    old_snap = load_snapshot(old_path)
    new_snap = old_snap.model_copy(deep=True)
    new_snap.opencode_fetched_at = "2026-02-01T00:00:00Z"
    new_snap.models[0].status = "deprecated"
    new_snap.models[0].monthly_allowance = 999.0
    new_path = tmp_path / "new_snapshot.json"
    save_snapshot(new_snap, new_path)

    rc_table = main(["diff", "--old", str(old_path), "--new", str(new_path)])
    assert rc_table == 0
    cap_diff = capsys.readouterr()
    assert "Snapshot diff (plan: go)" in cap_diff.out
    assert cap_diff.err == ""
    assert "Status changes:" in cap_diff.out

    rc_json = main(["diff", "--old", str(old_path), "--new", str(new_path), "--format", "json"])
    assert rc_json == 0
    diff_data = json.loads(capsys.readouterr().out)
    assert diff_data["status_changes"]["alpha-flash"] == {
        "old": "active",
        "new": "deprecated",
    }

    rc_fail = main(["diff", "--old", str(old_path), "--new", str(new_path), "--fail-on-change"])
    assert rc_fail == 2
    capsys.readouterr()

    rc_same = main(
        [
            "diff",
            "--old",
            str(old_path),
            "--new",
            str(old_path),
            "--fail-on-change",
        ]
    )
    assert rc_same == 0
    assert "No catalog or tier changes detected." in capsys.readouterr().out

    out_path = tmp_path / "diff.txt"
    rc_out = main(
        [
            "diff",
            "--old",
            str(old_path),
            "--new",
            str(new_path),
            "-o",
            str(out_path),
        ]
    )
    assert rc_out == 0
    assert "Snapshot diff" in out_path.read_text(encoding="utf-8")


def test_cli_diff_default_new_and_required_old(tmp_path, capsys):
    old_path = create_temp_snapshot(tmp_path)
    new_snap = load_snapshot(old_path)
    new_snap.opencode_fetched_at = "2026-03-01T00:00:00Z"

    with patch(
        "opencode_go_model_optimizer.cli._load_or_fetch_snapshot",
        return_value=LoadedSnapshot(new_snap, "live"),
    ):
        rc = main(
            [
                "diff",
                "--old",
                str(old_path),
                "--plan",
                "go-plus",
                "--profile",
                "engineering",
            ]
        )
    assert rc == 0
    assert "plan: go-plus" in capsys.readouterr().out

    with pytest.raises(SystemExit) as exc:
        main(["diff", "--new", str(old_path)])
    assert exc.value.code == 2
    assert "--old" in capsys.readouterr().err


def test_prefer_validation_errors(capsys):
    for bad in ("nope", "bogus=x", "heavy="):
        with pytest.raises(SystemExit) as exc:
            main(["select", "--prefer", bad])
        assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "TIER=MODEL_ID" in err
    assert "unknown tier" in err
    assert "missing a model id" in err


def test_prefer_unknown_model_warns(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--snapshot", str(snap_path), "--prefer", "heavy=does-not-exist"])
    assert rc == 0
    cap = capsys.readouterr()
    message = (
        "opencode-go-model-optimizer: warning: preferred model 'does-not-exist' "
        "for tier 'heavy' not found; ignoring"
    )
    assert message in cap.err
    assert cap.err.count(message) == 1
    json.loads(cap.out)


def test_prefer_full_id_is_honored_without_warning(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(
        [
            "select",
            "--snapshot",
            str(snap_path),
            "--prefer",
            "heavy=opencode-go/alpha-flash",
        ]
    )
    assert rc == 0
    cap = capsys.readouterr()
    assert "warning" not in cap.err
    assert json.loads(cap.out)["tiers"]["heavy"] == "opencode-go/alpha-flash"


def test_prefer_bare_id_is_honored_without_warning(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(["select", "--snapshot", str(snap_path), "--prefer", "heavy=alpha-flash"])
    assert rc == 0
    cap = capsys.readouterr()
    assert "warning" not in cap.err
    assert json.loads(cap.out)["tiers"]["heavy"] == "opencode-go/alpha-flash"


def test_prefer_full_id_unknown_or_skipped_warns(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(
        [
            "select",
            "--snapshot",
            str(snap_path),
            "--skip",
            "opencode-go/alpha-flash",
            "--prefer",
            "heavy=opencode-go/alpha-flash",
            "--prefer",
            "light=opencode-go/does-not-exist",
        ]
    )
    assert rc == 0
    cap = capsys.readouterr()
    err = cap.err
    assert "preferred model 'opencode-go/alpha-flash' for tier 'heavy'" in err
    assert "preferred model 'opencode-go/does-not-exist' for tier 'light'" in err
    assert json.loads(cap.out)["tiers"]["heavy"] != "opencode-go/alpha-flash"


def test_prefer_pin_excluded_by_cost_or_deprecated_warns(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    rc = main(
        [
            "select",
            "--snapshot",
            str(snap_path),
            "--max-output-cost",
            "5.0",
            "--prefer",
            "heavy=golf-pro",
            "--prefer",
            "balanced=lima-embedding",
        ]
    )
    assert rc == 0
    cap = capsys.readouterr()
    err = cap.err
    assert "preferred model 'golf-pro' for tier 'heavy' not found; ignoring" in err
    assert "preferred model 'lima-embedding' for tier 'balanced' not found; ignoring" in err
    out = json.loads(cap.out)["tiers"]
    assert out["heavy"] != "opencode-go/golf-pro"
    assert out["balanced"] != "opencode-go/lima-embedding"


def test_cache_ttl_env_invalid(monkeypatch, capsys):
    from opencode_go_model_optimizer.cli import _env_cache_ttl

    monkeypatch.setenv("OPENCODE_GO_CACHE_TTL", "abc")
    assert _env_cache_ttl() == 0
    assert "invalid OPENCODE_GO_CACHE_TTL" in capsys.readouterr().err
    monkeypatch.setenv("OPENCODE_GO_CACHE_TTL", "-5")
    assert _env_cache_ttl() == 0
    assert "invalid" in capsys.readouterr().err
    monkeypatch.setenv("OPENCODE_GO_CACHE_TTL", "60")
    assert _env_cache_ttl() == 60
    assert capsys.readouterr().err == ""


def _offline(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("opencode_go_model_optimizer.cli.fetch_and_build_snapshot", boom)


def test_live_fetch_failure_warns_and_uses_consumer_cache(tmp_path, monkeypatch, capsys):
    save_cached_snapshot(load_snapshot(create_temp_snapshot(tmp_path)))
    _offline(monkeypatch)
    rc = main(["select"])  # no --cache-ttl: the cache is used regardless of age
    cap = capsys.readouterr()
    assert rc == 0
    assert "warning: live fetch failed (ConnectError: offline); using local cache fetched at" in (
        cap.err
    )
    assert " old)" in cap.err
    assert json.loads(cap.out)["snapshot"]["source"] == "stale-cache"


def test_live_fetch_failure_without_cache_suggests_snapshot(monkeypatch, capsys):
    _offline(monkeypatch)
    assert main(["select"]) == 1
    err = capsys.readouterr().err
    assert "live fetch failed (ConnectError: offline) and no local cache exists" in err
    assert "--snapshot FILE" in err and "'fetch'" in err


def test_successful_live_fetch_populates_consumer_cache(tmp_path, monkeypatch):
    snap = load_snapshot(create_temp_snapshot(tmp_path))
    monkeypatch.setattr(
        "opencode_go_model_optimizer.cli.fetch_and_build_snapshot", lambda **k: snap
    )
    assert main(["select", "-o", str(tmp_path / "out.json")]) == 0
    assert get_cache_snapshot_path("go").exists()


def test_age_formatting():
    now = datetime.now(UTC)
    assert _age((now - timedelta(days=3, hours=4)).isoformat()) == "3d 4h"
    assert _age((now - timedelta(minutes=90)).isoformat()) == "1h 30m"
    assert _age((now - timedelta(minutes=5)).replace(tzinfo=None).isoformat()) == "0h 5m"
    assert _age("garbage") == "unknown"


def test_main_error_handling(tmp_path, capsys, monkeypatch):
    rc = main(["select", "--snapshot", str(tmp_path / "missing.json")])
    assert rc == 1
    assert "opencode-go-model-optimizer: error: FileNotFoundError" in capsys.readouterr().err

    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    rc = main(["rank", "--snapshot", str(bad)])
    err = capsys.readouterr().err
    assert rc == 1
    assert err.startswith("opencode-go-model-optimizer: error:")
    assert err.count("\n") == 1

    def http_boom(args):
        raise httpx.ConnectError("down")

    monkeypatch.setattr("opencode_go_model_optimizer.cli.handle_fetch", http_boom)
    assert main(["fetch"]) == 1
    assert "ConnectError: down" in capsys.readouterr().err

    def interrupt(args):
        raise KeyboardInterrupt

    monkeypatch.setattr("opencode_go_model_optimizer.cli.handle_fetch", interrupt)
    assert main(["fetch"]) == 130


def test_invalid_cache_ttl_env_warns_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENCODE_GO_CACHE_TTL", "abc")
    ref = str(create_temp_snapshot(tmp_path))
    assert main(["select", "--snapshot", ref, "--format", "compact"]) == 0
    assert capsys.readouterr().err.count("invalid OPENCODE_GO_CACHE_TTL") == 1


def test_select_evaluates_pareto_once_per_plan(tmp_path, monkeypatch, capsys):
    from opencode_go_model_optimizer.engine import tiers

    calls = []
    real = tiers.evaluate_pareto
    monkeypatch.setattr(tiers, "evaluate_pareto", lambda *a, **k: calls.append(1) or real(*a, **k))
    snap_path = create_temp_snapshot(tmp_path)
    assert main(["select", "--plan", "go", "--snapshot", str(snap_path), "--top-n", "3"]) == 0
    capsys.readouterr()
    assert len(calls) == 1

    calls.clear()
    assert main(["select", "--snapshot", str(snap_path), "--top-n", "3"]) == 0
    capsys.readouterr()
    assert len(calls) == 3


def test_write_output_is_atomic(tmp_path, monkeypatch):
    import os

    from opencode_go_model_optimizer.cli import _write_output

    target = tmp_path / "sub" / "out.txt"
    target.parent.mkdir()
    target.write_text("old\n")
    seen = []
    real_replace = os.replace

    def spy(src, dst):
        seen.append((Path(dst).read_text(), Path(src).read_text()))
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    _write_output("new", str(target))
    assert seen == [("old\n", "new\n")]
    assert target.read_text() == "new\n"
    assert [p.name for p in target.parent.iterdir()] == ["out.txt"]


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        parse_args(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.startswith("opencode-go-model-optimizer ")


def test_help_epilog_lists_exit_codes(capsys):
    with pytest.raises(SystemExit):
        parse_args(["--help"])
    out = capsys.readouterr().out
    assert "exit codes:" in out
    assert "130  interrupted" in out
    assert "4    Pareto unavailable" in out
    assert "report" not in out


def test_report_command_removed(capsys):
    with pytest.raises(SystemExit) as exc:
        parse_args(["report"])
    assert exc.value.code == 2
    assert "invalid choice: 'report'" in capsys.readouterr().err


def test_snapshot_source_tracking(tmp_path):
    snap_path = create_temp_snapshot(tmp_path)
    assert _load_or_fetch_snapshot(str(snap_path)).source == "file"

    dummy = Snapshot(
        schema_version=4,
        opencode_fetched_at="2026-01-01T00:00:00Z",
        plan="go",
        models=[make_model("m1")],
        metadata=SnapshotMetadata(),
    )
    with patch("opencode_go_model_optimizer.cli.fetch_and_build_snapshot", return_value=dummy):
        assert _load_or_fetch_snapshot().source == "live"
    with patch("opencode_go_model_optimizer.cli.load_cached_snapshot", return_value=dummy):
        assert _load_or_fetch_snapshot(cache_ttl=60).source == "cache"
    with (
        patch(
            "opencode_go_model_optimizer.cli.fetch_and_build_snapshot",
            side_effect=httpx.ConnectError("down"),
        ),
        patch("opencode_go_model_optimizer.cli.load_cached_snapshot", return_value=dummy),
    ):
        assert _load_or_fetch_snapshot().source == "stale-cache"


def test_select_json_snapshot_provenance(tmp_path, capsys):
    snap_path = create_temp_snapshot(tmp_path)
    snap = load_snapshot(snap_path)
    assert main(["select", "--plan", "go", "--snapshot", str(snap_path), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert list(data) == [
        "plan",
        "tiers",
        "names",
        "snapshot",
        "settings",
        "generated_at",
        "opencode_fetched_at",
        "intelligence_fetched_at",
    ]
    assert data["snapshot"]["source"] == "file"
    assert "fetched_at" not in data["snapshot"]
    assert data["generated_at"].endswith("Z")
    assert data["opencode_fetched_at"] == snap.opencode_fetched_at
    assert data["intelligence_fetched_at"] == snap.intelligence_fetched_at

    assert main(["rank", "--snapshot", str(snap_path), "--format", "json"]) == 0
    ranked = json.loads(capsys.readouterr().out)
    assert list(ranked) == [
        "generated_at",
        "opencode_fetched_at",
        "intelligence_fetched_at",
        "models",
    ]
    assert ranked["opencode_fetched_at"] == snap.opencode_fetched_at


def test_select_strict_empty_tier(tmp_path, capsys):
    snap = Snapshot(
        schema_version=4,
        opencode_fetched_at="2026-01-01T00:00:00Z",
        plan="go",
        models=[
            make_model(
                "only",
                input=1.0,
                output=2.0,
                monthly_allowance=10.0,
                plan_allowances={"go": 10.0},
                aa_iq=60.0,
                aa_engineering=55.0,
            )
        ],
        metadata=SnapshotMetadata(),
    )
    path = tmp_path / "one.json"
    save_snapshot(snap, path)
    args = ["select", "--plan", "go", "--snapshot", str(path), "--format", "compact"]
    assert main(args) == 0
    capsys.readouterr()
    assert main([*args, "--strict"]) == 3
    captured = capsys.readouterr()
    assert (
        "opencode-go-model-optimizer: error: no model available for tier(s): free"
    ) in captured.err

    # The default all-plan run names the plan in strict-mode errors.
    assert main(["select", "--snapshot", str(path), "--format", "compact", "--strict"]) == 3
    captured = capsys.readouterr()
    assert "go:free, go-plus:free, go-teams:free" in captured.err


def test_parse_at_utc_normalization_and_validation():
    naive = parse_args(["select", "--at", "2026-06-01T12:00:00"]).at
    assert naive == datetime(2026, 6, 1, 12, 0, tzinfo=UTC)

    offset = parse_args(["select", "--at", "2026-06-01T14:00:00+02:00"]).at
    assert offset == datetime(2026, 6, 1, 12, 0, tzinfo=UTC)

    with pytest.raises(SystemExit):
        parse_args(["select", "--at", "not-a-timestamp"])


def test_cli_missing_aa_benchmarks_fail_with_reason(tmp_path, capsys):
    snap = load_snapshot(create_temp_snapshot(tmp_path))
    for model in snap.models:
        model.aa_iq = None
        model.aa_engineering = None
        model.aa_categories = {}
    snap.metadata.benchmark_source = "none"
    snap.metadata.benchmark_error = "Artificial Analysis returned HTTP 429"
    snap.metadata.benchmark_error_transient = True
    snap_path = tmp_path / "no_aa.json"
    save_snapshot(snap, snap_path)

    commands = (
        ["select", "--snapshot", str(snap_path), "--format", "json"],
        ["rank", "--snapshot", str(snap_path), "--format", "json"],
        ["diff", "--old", str(snap_path), "--new", str(snap_path), "--format", "json"],
    )
    for command in commands:
        assert main(command) == 4
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "BenchmarksUnavailableError" in captured.err
        assert "no eligible models have benchmark data" in captured.err
        assert "Artificial Analysis returned HTTP 429" in captured.err


def test_cli_select_uses_stale_aa_data_and_reports_error(tmp_path, capsys):
    """Stale intelligence is still usable; picks succeed and carry the AA error."""
    snap = load_snapshot(create_temp_snapshot(tmp_path))
    snap.metadata.benchmark_source = "aa_stale"
    snap.metadata.benchmark_error = "Artificial Analysis returned HTTP 429"
    path = tmp_path / "stale.json"
    save_snapshot(snap, path)

    assert main(["select", "--snapshot", str(path), "--format", "json", "--explain"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["snapshot"]["benchmark_source"] == "aa_stale"
    assert data["snapshot"]["benchmark_error"] == "Artificial Analysis returned HTTP 429"
    assert data["tiers"]["heavy"] == "opencode-go/india-4"

    assert main(["rank", "--snapshot", str(path), "--format", "json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["models"]) > 0


def test_cli_env_aa_cache_ttl_accepts_inf(monkeypatch):
    monkeypatch.delenv("OPENCODE_GO_AA_CACHE_TTL", raising=False)
    assert _aa_cache_ttl(argparse.Namespace(aa_cache_ttl=None)) == 86400

    monkeypatch.setenv("OPENCODE_GO_AA_CACHE_TTL", "inf")
    assert math.isinf(_aa_cache_ttl(argparse.Namespace(aa_cache_ttl=None)))
    # Explicit --aa-cache-ttl still wins over the env value.
    assert _aa_cache_ttl(argparse.Namespace(aa_cache_ttl=600)) == 600


def _snapshot_with_aa_error(tmp_path, message: str, *, transient: bool):
    snap = load_snapshot(create_temp_snapshot(tmp_path))
    for model in snap.models:
        model.aa_iq = None
        model.aa_engineering = None
        model.aa_categories = {}
    snap.metadata.benchmark_source = "none"
    snap.metadata.benchmark_error = message
    snap.metadata.benchmark_error_transient = transient
    snap_path = tmp_path / "aa_err.json"
    save_snapshot(snap, snap_path)
    return snap_path


def test_cli_transient_aa_error_exits_four(tmp_path, capsys):
    snap_path = _snapshot_with_aa_error(
        tmp_path, "Artificial Analysis returned HTTP 429", transient=True
    )

    # A transient failure is reported neutrally as exit 4, not as a real error.
    assert main(["select", "--snapshot", str(snap_path)]) == 4
    err = capsys.readouterr().err
    assert "HTTP 429" in err

    assert main(["rank", "--snapshot", str(snap_path)]) == 4
    assert "HTTP 429" in capsys.readouterr().err
    assert main(["diff", "--old", str(snap_path), "--new", str(snap_path)]) == 4
    assert "HTTP 429" in capsys.readouterr().err


def test_cli_real_aa_error_exits_one(tmp_path, capsys):
    snap_path = _snapshot_with_aa_error(
        tmp_path, "Artificial Analysis returned HTTP 401 (invalid key)", transient=False
    )
    assert main(["select", "--snapshot", str(snap_path)]) == 1
    err = capsys.readouterr().err
    assert "HTTP 401" in err

    # No eligible benchmarks and no recorded AA failure is also a real failure.
    snap = load_snapshot(create_temp_snapshot(tmp_path))
    for model in snap.models:
        model.aa_iq = None
        model.aa_engineering = None
        model.aa_categories = {}
    no_bench_path = tmp_path / "no_bench.json"
    save_snapshot(snap, no_bench_path)
    assert main(["select", "--snapshot", str(no_bench_path)]) == 1
    capsys.readouterr()


def test_cli_select_passes_aa_cache_ttl(tmp_path, monkeypatch, capsys):
    snap = load_snapshot(create_temp_snapshot(tmp_path))
    seen: list[dict[str, object]] = []

    def fake_fetch(**kwargs):
        seen.append(kwargs)
        return snap

    monkeypatch.setattr("opencode_go_model_optimizer.cli.fetch_and_build_snapshot", fake_fetch)

    # Default AA cache TTL is 86400s (24h).
    monkeypatch.delenv("OPENCODE_GO_AA_CACHE_TTL", raising=False)
    assert main(["fetch", "--out", str(tmp_path / "default.json")]) == 0
    capsys.readouterr()
    assert seen[-1].get("aa_cache_ttl") == 86400

    # OPENCODE_GO_AA_CACHE_TTL=0 or --aa-cache-ttl 0 forces live fetch (not passed as > 0).
    assert main(["fetch", "--aa-cache-ttl", "0", "--out", str(tmp_path / "live.json")]) == 0
    capsys.readouterr()
    assert "aa_cache_ttl" not in seen[-1]

    # Invalid env var or negative CLI value warns and falls back to 86400.
    monkeypatch.setenv("OPENCODE_GO_AA_CACHE_TTL", "bad")
    assert main(["fetch", "--out", str(tmp_path / "bad_env.json")]) == 0
    assert "invalid OPENCODE_GO_AA_CACHE_TTL='bad'; using 86400" in capsys.readouterr().err
    assert seen[-1].get("aa_cache_ttl") == 86400

    monkeypatch.setenv("OPENCODE_GO_AA_CACHE_TTL", "28800")

    assert main(["select", "--format", "compact"]) == 0
    capsys.readouterr()
    assert seen[-1].get("aa_cache_ttl") == 28800

    assert main(["fetch", "--aa-cache-ttl", "600", "--out", str(tmp_path / "out.json")]) == 0
    capsys.readouterr()
    assert seen[-1].get("aa_cache_ttl") == 600

    assert main(["fetch", "--aa-cache-ttl", "-5", "--out", str(tmp_path / "neg.json")]) == 0
    assert "invalid --aa-cache-ttl=-5; using 86400" in capsys.readouterr().err
    assert seen[-1].get("aa_cache_ttl") == 86400


def test_cli_prints_aa_telemetry_to_stderr(tmp_path, monkeypatch, capsys):
    base = load_snapshot(create_temp_snapshot(tmp_path))

    # 1. Cache hit telemetry across duration ranges
    for age_secs, expected_label in (
        (30, "<1m"),
        (1800, "30m"),
        (8100, "2h 15m"),
        (90000, "1d 1h"),
    ):
        snap_cache = base.model_copy(deep=True)
        snap_cache.metadata.benchmark_source = "aa_cache"
        snap_cache.metadata.benchmark_stats = {
            "requests": 0,
            "cache_hit": True,
            "cache_age_seconds": age_secs,
        }
        monkeypatch.setattr(
            "opencode_go_model_optimizer.cli.fetch_and_build_snapshot",
            lambda s=snap_cache, **k: s,
        )
        assert main(["fetch", "--out", str(tmp_path / "c.json")]) == 0
        assert (
            f"Artificial Analysis: cache hit (0 requests; age {expected_label})"
            in capsys.readouterr().err
        )

    # 2. Cooldown telemetry
    snap_cool = base.model_copy(deep=True)
    snap_cool.metadata.benchmark_stats = {
        "requests": 0,
        "cooldown_active": True,
        "ratelimit_reset": "2026-11-28T19:49:29Z",
    }
    monkeypatch.setattr(
        "opencode_go_model_optimizer.cli.fetch_and_build_snapshot", lambda **k: snap_cool
    )
    assert main(["fetch", "--out", str(tmp_path / "cool.json")]) == 0
    assert (
        "Artificial Analysis: 0 requests (cooldown active until 2026-11-28T19:49:29Z)"
        in capsys.readouterr().err
    )

    # 3. Live fetch telemetry without limit header
    snap_rem = base.model_copy(deep=True)
    snap_rem.metadata.benchmark_stats = {"requests": 4, "ratelimit_remaining": 5}
    monkeypatch.setattr(
        "opencode_go_model_optimizer.cli.fetch_and_build_snapshot", lambda **k: snap_rem
    )
    assert main(["fetch", "--out", str(tmp_path / "rem.json")]) == 0
    assert "Artificial Analysis: 4 request(s) used, 5 remaining" in capsys.readouterr().err

    # 4. Live fetch telemetry + select JSON benchmark_stats
    snap_live = base.model_copy(deep=True)
    for m in snap_live.models:
        if not m.is_zero_cost:
            m.aa_iq = 70.0
            m.aa_engineering = 65.0
            m.speed_tps = 90.0
    snap_live.metadata.benchmark_source = "aa_live"
    snap_live.metadata.benchmark_stats = {
        "requests": 4,
        "pages_fetched": 4,
        "ratelimit_limit": 100,
        "ratelimit_remaining": 96,
        "ratelimit_reset": "2026-11-28T19:49:29Z",
    }
    monkeypatch.setattr(
        "opencode_go_model_optimizer.cli.fetch_and_build_snapshot", lambda **k: snap_live
    )
    assert main(["select", "--format", "json"]) == 0
    cap = capsys.readouterr()
    assert (
        "Artificial Analysis: 4 request(s) used, 96/100 remaining, resets at 2026-11-28T19:49:29Z"
        in cap.err
    )
    assert json.loads(cap.out)["snapshot"]["benchmark_stats"]["requests"] == 4
