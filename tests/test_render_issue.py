"""Tests for scripts/render_optimizer_issue.py and the single-method renderers."""

import importlib
import importlib.util
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from tests.factories import make_model

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "render_optimizer_issue.py"
_SPEC = importlib.util.spec_from_file_location("render_optimizer_issue", _SCRIPT_PATH)
assert _SPEC and _SPEC.loader
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)

_STAMPS = {
    "generated_at": "2026-11-28T07:00:12Z",
    "opencode_fetched_at": "2026-11-28T07:00:10Z",
    "intelligence_fetched_at": "2026-11-27T21:00:00Z",
}


def _rank_payload(models: list[dict]) -> dict:
    """Build a rank --format json object for renderer fixtures."""
    return {**_STAMPS, "models": models}


def _select_payload(*, benchmark_source: str = "aa_live") -> dict:
    """Build a select --format json --explain payload for renderer fixtures."""
    return {
        "plan": "go",
        **_STAMPS,
        "snapshot": {
            "source": "file",
            "benchmark_source": benchmark_source,
        },
        "settings": {
            "top_n": 1,
            "profile": "general",
            "price_basis": "blended",
            "burn_basis": "auto",
            "allow_global_region": True,
            "allow_paid_training": False,
            "allow_free_training": True,
            "max_retention_days": None,
            "require_zdr": False,
            "min_context": 0,
            "min_output": 0,
            "max_output_cost": None,
            "max_burn": None,
            "skip": [],
            "prefer": {},
        },
        "tiers": {
            "heavy": "opencode-go/model-a",
            "balanced": "opencode-go/model-b",
            "light": "opencode-go/model-c",
            "free": "opencode-go/model-free",
        },
        "explanations": {
            "heavy": {
                "model_id": "opencode-go/model-a",
                "name": "Model A",
                "monthly_allowance": 30.0,
                "output_cost_per_1m": 10.0,
                "turn_cost_usd": 0.01,
                "quota_burn_pct": 47.17,
                "aa_iq": 88.5,
                "aa_engineering": 91.2,
                "speed_tps": 64.0,
                "bpe": 1.425,
                "is_pareto": True,
                "context": 1048576,
                "requests_per_5h": 440,
                "requests_per_month": 2120,
                "burn_basis_used": "estimate",
            },
            "free": {
                "model_id": "opencode-go/model-free",
                "name": "Model Free",
                "monthly_allowance": "unlimited",
                "output_cost_per_1m": 0.0,
                "turn_cost_usd": 0.0,
                "quota_burn_pct": 0.0,
                "context": 262144,
            },
        },
        "excluded": [
            {"model_id": "opencode-go/old", "reasons": ["status is 'deprecated' (unavailable)"]},
        ],
    }


def _rank_models() -> list[dict]:
    return [
        {
            "full_id": "opencode-go/model-a",
            "name": "Model A",
            "tier": "heavy",
            "bpe": 1.0,
            "aa_iq": 90.0,
            "aa_engineering": 95.0,
            "effective_quality": 88.5,
            "composite_burn_pct": 47.2,
            "monthly_allowance": 30.0,
            "cost": {"output": 10.0},
            "limit": {"context": 1048576},
            "is_pareto": True,
            "rank": 1,
        },
        {
            "full_id": "opencode-go/model-b",
            "name": "Model B",
            "tier": "balanced",
            "bpe": 0.5,
            "aa_iq": 60.0,
            "aa_engineering": 65.0,
            "effective_quality": 61.5,
            "composite_burn_pct": 20.0,
            "cost": {"output": 4.0},
            "limit": {"context": 131072},
            "is_pareto": False,
            "rank": 2,
        },
        {
            "full_id": "opencode-go/model-no-aa",
            "name": "No AA",
            "tier": None,
            "aa_iq": None,
            "aa_engineering": None,
            "composite_burn_pct": 1.0,
            "cost": {"output": 2.0},
            "limit": {"context": 64000},
            "rank": 3,
        },
        {
            "full_id": "opencode-go/model-free",
            "name": "Model Free",
            "tier": "free",
            "is_zero_cost": True,
            "composite_burn_pct": 0.0,
            "limit": {"context": 262144},
            "rank": 4,
        },
    ]


def test_render_issue_markdown(tmp_path: Path) -> None:
    payload = _select_payload()
    select_path = tmp_path / "select.json"
    select_path.write_text(json.dumps(payload), encoding="utf-8")
    rank_path = tmp_path / "rank.json"
    rank_path.write_text(json.dumps(_rank_payload(_rank_models())), encoding="utf-8")
    out_path = tmp_path / "issue.md"

    assert (
        _MOD.main(
            [
                "--select-json",
                str(select_path),
                "--rank-json",
                str(rank_path),
                "--run-url",
                "https://github.com/example/repo/actions/runs/42",
                "--site-url",
                "https://example.github.io/repo/",
                "--output",
                str(out_path),
            ]
        )
        == 0
    )
    md = out_path.read_text(encoding="utf-8")
    assert "## OpenCode Go Model Optimizer — Latest Tier Selections" in md
    assert "### Tier Selections" in md
    assert "| **heavy** | `opencode-go/model-a` |" in md
    assert "### Run Settings" in md
    assert "Global regions**: allowed" in md
    assert "#### Visual Tier Summary" in md
    assert 'title "Tier Comparison: Benchmark Scores vs Quota Burn %"' in md
    assert "estimated requests: 440 / 5h, 2,120 / month" in md
    assert "### Full Comparison Catalog (`rank`)" in md
    assert "All 4 models evaluated by `rank`." in md
    assert "Source: Artificial Analysis (artificialanalysis.ai)" in md
    assert "Intelligence rankings outdated" not in md
    assert "[select.json](https://example.github.io/repo/select.json)" in md
    assert "[models.json](https://example.github.io/repo/models.json)" in md
    assert "[go](https://example.github.io/repo/plans/go.json)" in md
    assert ".." not in md


def test_render_issue_accepts_all_plan_collection() -> None:
    primary = _select_payload()
    payload = {
        **primary,
        "schema_version": 1,
        "plans": {
            "go": primary,
            "go-plus": {**primary, "plan": "go-plus"},
            "go-teams": {**primary, "plan": "go-teams"},
        },
    }

    md = _MOD.render_issue_markdown(payload, _rank_models())

    assert "## OpenCode Go Model Optimizer — Latest Tier Selections" in md
    assert "**Plan**: `go`" in md
    assert "| **heavy** | `opencode-go/model-a` |" in md

    tabbed = _MOD.render_issue_markdown(payload, _rank_models(), plan_tabs=True)
    assert "data-plan-tabs" in tabbed
    assert 'data-plan-tab="go"' in tabbed
    assert 'data-plan-tab="go-plus"' in tabbed
    assert 'data-plan-tab="go-teams"' in tabbed
    assert 'id="plan-panel-go-teams"' in tabbed
    assert 'class="plan-panel-title"' in tabbed
    assert "<td><code>opencode-go/model-a</code></td>" in tabbed
    assert "Why these picks" in tabbed
    assert "### Update Explanation" not in tabbed

    compact = _MOD.render_issue_markdown(
        payload,
        _rank_models(),
        plan_tabs=True,
        compact=True,
        site_url="https://example.github.io/repo/",
    )
    assert compact.startswith("# OpenCode Go Model Optimizer")
    assert "data-plan-tabs" in compact
    assert "Full Comparison Catalog" not in compact
    assert "Other Choices & Published Data" not in compact
    assert "Full Script Output" not in compact


def test_render_cli_writes_plan_tab_readme(tmp_path: Path) -> None:
    primary = _select_payload()
    payload = {
        **primary,
        "schema_version": 1,
        "plans": {
            "go": primary,
            "go-plus": {**primary, "plan": "go-plus"},
            "go-teams": {**primary, "plan": "go-teams"},
        },
    }
    select_path = tmp_path / "select.json"
    select_path.write_text(json.dumps(payload), encoding="utf-8")
    issue_path = tmp_path / "issue.md"
    readme_path = tmp_path / "README.md"

    assert (
        _MOD.main(
            [
                "--select-json",
                str(select_path),
                "--output",
                str(issue_path),
                "--readme-output",
                str(readme_path),
            ]
        )
        == 0
    )
    assert "data-plan-tabs" in readme_path.read_text(encoding="utf-8")
    assert "data-plan-tabs" not in issue_path.read_text(encoding="utf-8")


def test_stale_banner_leads_every_surface(tmp_path: Path) -> None:
    payload = _select_payload(benchmark_source="aa_stale")
    payload["snapshot"]["benchmark_error"] = "Artificial Analysis returned HTTP 429"
    select_path = tmp_path / "select.json"
    select_path.write_text(json.dumps(payload), encoding="utf-8")
    rank_path = tmp_path / "rank.json"
    rank_path.write_text(json.dumps(_rank_payload(_rank_models())), encoding="utf-8")
    issue_path = tmp_path / "issue.md"
    analysis_path = tmp_path / "analysis.md"
    data_path = tmp_path / "data.md"
    charts = tmp_path / "charts"

    assert (
        _MOD.main(
            [
                "--select-json",
                str(select_path),
                "--rank-json",
                str(rank_path),
                "--output",
                str(issue_path),
                "--analysis-output",
                str(analysis_path),
                "--data-output",
                str(data_path),
                "--charts-dir",
                str(charts),
            ]
        )
        == 0
    )
    comment = _MOD.render_optimizer_output_comment(
        select_payload=payload, status=0, snapshot_payload={"metadata": payload["snapshot"]}
    )
    for rendered in (
        issue_path.read_text(encoding="utf-8"),
        analysis_path.read_text(encoding="utf-8"),
        data_path.read_text(encoding="utf-8"),
        comment,
    ):
        text = rendered.lstrip()
        if text.startswith("<!--"):
            text = text.split("-->", 1)[1].lstrip()
        assert text.startswith("> [!WARNING]")
        assert "Intelligence rankings outdated" in rendered
        assert "Artificial Analysis returned HTTP 429" in rendered
        assert _STAMPS["intelligence_fetched_at"] in rendered
        assert "old)" in rendered
    assert "Intelligence rankings outdated" in issue_path.read_text(encoding="utf-8")


def test_data_page_lists_every_catalogue_model(tmp_path: Path) -> None:
    payload = _select_payload()
    # Leave model-b and model-c unselected so they appear as eligible/unselected.
    payload["tiers"] = {
        "heavy": "opencode-go/model-a",
        "free": "opencode-go/model-free",
    }
    rank_models = _rank_models()
    select_path = tmp_path / "select.json"
    select_path.write_text(json.dumps(payload), encoding="utf-8")
    rank_path = tmp_path / "rank.json"
    rank_path.write_text(json.dumps(_rank_payload(rank_models)), encoding="utf-8")
    data_path = tmp_path / "data.md"
    models_path = tmp_path / "models.json"

    assert (
        _MOD.main(
            [
                "--select-json",
                str(select_path),
                "--rank-json",
                str(rank_path),
                "--site-url",
                "https://example.github.io/repo/",
                "--data-output",
                str(data_path),
                "--models-output",
                str(models_path),
            ]
        )
        == 0
    )
    md = data_path.read_text(encoding="utf-8")
    assert "## All models in the catalogue" in md
    assert "| `opencode-go/model-a` | Model A | selected | heavy | yes | 1 |" in md
    assert "dominated on the Pareto frontier" in md
    assert "no AA ranking" in md
    assert "| `opencode-go/old` | - | dropped | - | unknown | - |" in md
    assert "[models.json](models.json ':ignore')" in md

    rows = json.loads(models_path.read_text(encoding="utf-8"))
    assert len(rows) == len(rank_models) + 1
    by_id = {row["model_id"]: row for row in rows}
    assert by_id["opencode-go/model-a"]["status"] == "selected"
    assert by_id["opencode-go/model-b"]["reason"] == "dominated on the Pareto frontier"
    assert by_id["opencode-go/model-no-aa"]["aa_ranking"] is False
    assert by_id["opencode-go/model-free"]["status"] == "selected"
    assert by_id["opencode-go/model-free"]["tiers"] == ["free"]
    assert by_id["opencode-go/old"]["status"] == "dropped"


def test_data_page_finds_models_only_in_snapshot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Snapshot-only catalogue models are still published with a no-AA flag."""
    from optimizer_issue.common import build_models_rows

    rows = build_models_rows(
        _select_payload(),
        [],
        {
            "models": [
                {"id": "solo", "name": "Solo", "aa_iq": None, "aa_engineering": None},
                {"id": "scored", "name": "Scored", "aa_iq": 70.0, "aa_engineering": 60.0},
            ]
        },
    )
    by_id = {row["model_id"]: row for row in rows}
    capsys.readouterr()
    assert by_id["opencode-go/solo"]["aa_ranking"] is False
    assert by_id["opencode-go/scored"]["aa_ranking"] is True
    assert by_id["opencode-go/solo"]["status"] == "eligible"


def test_optimizer_output_comment_success_and_failure(tmp_path: Path) -> None:
    payload = _select_payload()
    ok = _MOD.render_optimizer_output_comment(select_payload=payload, status=0, sha="deadbeef")
    assert "<!-- optimizer-output-comment:commit=deadbeef -->" in ok
    assert "**Result**: PASS" in ok
    assert "| **heavy** | `opencode-go/model-a` |" in ok
    assert "> [!WARNING]" not in ok
    assert "*Source: Artificial Analysis (artificialanalysis.ai)*" in ok

    stderr = tmp_path / "select.err"
    stderr.write_text(
        "BenchmarksUnavailableError: no eligible paid models have benchmark data\n",
        encoding="utf-8",
    )
    fail = _MOD.render_optimizer_output_comment(select_payload=None, stderr_text=stderr, status=1)
    assert "**Result**: **FAILED** (exit `1`)**" in fail
    assert "<details open>" in fail
    assert "BenchmarksUnavailableError" in fail
    assert "Source: Artificial Analysis" not in fail


def test_render_ci_comment_markdown(tmp_path: Path) -> None:
    ci_dir = tmp_path / "ci"
    ci_dir.mkdir()
    (ci_dir / "format.txt").write_text("All checks passed!", encoding="utf-8")
    (ci_dir / "pytest.txt").write_text(
        "FAILED tests/test_foo.py - assert 1 == 2 ``` backticks inside", encoding="utf-8"
    )

    comment = _MOD.render_ci_comment_markdown(
        ci_dir=ci_dir,
        run_url="https://github.com/example/repo/actions/runs/12345",
        sha="abcdef123456",
        outcomes={"format": "success", "lint": "success", "pytest": "failure", "build": "success"},
    )
    assert "<!-- ci-job-results-comment" in comment
    assert "## CI Job Results" in comment
    assert "`abcdef123456`" in comment
    assert "| Check code formatting (`ruff format --check`) | `success` |" in comment
    assert "class Pytest failure;" in comment
    assert "````text" in comment


def test_render_analysis_markdown_and_cli(tmp_path: Path) -> None:
    from opencode_go_model_optimizer.formatters import format_rank_json

    m1 = make_model(
        "model-a",
        full_id="opencode-go/model-a",
        tier="heavy",
        bpe=1.0,
        aa_iq=90.0,
        aa_engineering=95.0,
        effective_quality=88.5,
        composite_burn_pct=50.0,
        monthly_allowance=30.0,
        cost={"output": 10.0},
        limit={"context": 1048576},
        is_pareto=True,
        rank=1,
    )
    rank_dict = _rank_payload(json.loads(format_rank_json([m1]))["models"])
    select_data = _select_payload()
    select_path = tmp_path / "select.json"
    select_path.write_text(json.dumps(select_data), encoding="utf-8")
    rank_path = tmp_path / "rank.json"
    rank_path.write_text(json.dumps(rank_dict), encoding="utf-8")
    plan_file = tmp_path / "go.json"
    plan_file.write_text(json.dumps(select_data), encoding="utf-8")
    free_matrix_file = tmp_path / "free_matrix.json"
    free_matrix_file.write_text(
        json.dumps([{"label": "Default", "flags": "", "model_id": "opencode-go/free-default"}]),
        encoding="utf-8",
    )
    analysis_out = tmp_path / "analysis.md"
    issue_out = tmp_path / "issue.md"
    charts_dir = tmp_path / "charts"

    res = subprocess.run(
        [
            sys.executable,
            str(_SCRIPT_PATH),
            "--select-json",
            str(select_path),
            "--rank-json",
            str(rank_path),
            "--plan-json",
            f"go={plan_file}",
            "--free-matrix-json",
            str(free_matrix_file),
            "--charts-dir",
            str(charts_dir),
            "--analysis-output",
            str(analysis_out),
            "--output",
            str(issue_out),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert res.returncode == 0
    content = analysis_out.read_text(encoding="utf-8")
    assert "Live Pareto Analysis & Catalog" in content
    assert "opencode-go/free-default" in content
    assert "flowchart LR" in content
    assert "pie showData" in content
    assert "![Live Pareto Frontier Curve](charts/pareto-frontier.svg)" in content
    assert "![Multi-Plan Comparison](charts/multi-plan-comparison.svg)" in content
    assert "![Catalog Ranking Breakdown](charts/catalog-ranking.svg)" in content
    assert "### Full Comparison Catalog (`rank`)" in issue_out.read_text(encoding="utf-8")
    for name in ("pareto-frontier.svg", "catalog-ranking.svg", "multi-plan-comparison.svg"):
        svg_path = charts_dir / name
        assert svg_path.is_file()
        root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
        assert root.tag.endswith("svg")
        if name == "pareto-frontier.svg":
            assert "Heavy Band" in svg_path.read_text(encoding="utf-8")


def test_render_analysis_uses_stored_quality(tmp_path: Path) -> None:
    rank_models = [
        {
            "full_id": "opencode-go/model-a",
            "aa_iq": 80.0,
            "aa_engineering": 95.0,
            "effective_quality": 89.0,
            "composite_burn_pct": 50.0,
            "cost": {"output": 10.0},
            "limit": {"context": 1000000},
            "is_pareto": True,
            "rank": 1,
        },
        {
            "full_id": "opencode-go/model-dominated",
            "aa_iq": 60.0,
            "aa_engineering": 90.0,
            "effective_quality": 78.0,
            "composite_burn_pct": 70.0,
            "cost": {"output": 5.0},
            "limit": {"context": 500000},
            "is_pareto": False,
            "rank": 2,
        },
    ]
    md = _MOD.render_analysis_markdown(
        select_payload=_select_payload(),
        rank_models=rank_models,
        charts_dir=tmp_path / "charts",
    )
    assert "- **Top Frontier Quality**: `89.0`" in md
    assert "| `opencode-go/model-a` | 80.0 | 95.0 | `89.0` | 50.0% |" in md
    assert "`84.5`" not in md
    assert (tmp_path / "charts" / "pareto-frontier.svg").is_file()


def test_render_ci_comment_cli(tmp_path: Path) -> None:
    ci_dir = tmp_path / "ci"
    ci_dir.mkdir()
    (ci_dir / "format.txt").write_text("OK", encoding="utf-8")
    out_path = tmp_path / "comment.md"
    res = subprocess.run(
        [
            sys.executable,
            str(_SCRIPT_PATH),
            "--ci-dir",
            str(ci_dir),
            "--run-url",
            "https://github.com/example/repo/actions/runs/99",
            "--sha",
            "1234567890ab",
            "--format-outcome",
            "success",
            "--output",
            str(out_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert res.returncode == 0
    assert "`1234567890ab`" in out_path.read_text(encoding="utf-8")


def test_optimizer_issue_submodule_structure() -> None:
    package_dir = _SCRIPT_PATH.parent / "optimizer_issue"
    for filename in (
        "__init__.py",
        "common.py",
        "charts.py",
        "issue.py",
        "analysis.py",
        "data_page.py",
        "comments.py",
    ):
        assert (package_dir / filename).is_file()
    pkg = importlib.import_module("optimizer_issue")
    for name in ("common", "charts", "issue", "analysis", "data_page", "comments"):
        assert importlib.import_module(f"optimizer_issue.{name}") is not None
    for public_fn in (
        "generate_analysis_svgs",
        "render_analysis_markdown",
        "render_ci_comment_markdown",
        "render_data_markdown",
        "render_issue_markdown",
        "render_optimizer_output_comment",
    ):
        assert getattr(_MOD, public_fn) is getattr(pkg, public_fn)


def test_generate_analysis_svgs_without_plans_and_boolean_allowance(tmp_path: Path) -> None:
    charts_dir = tmp_path / "charts"
    generated = _MOD.generate_analysis_svgs(
        charts_dir=charts_dir,
        pareto_models=[],
        rank_models=[
            {"full_id": "opencode-go/m1", "aa_iq": 80.0, "effective_quality": 82.5, "rank": 1}
        ],
        plan_payloads=None,
        top_quality=85.0,
        heavy_cutoff=76.5,
        balanced_cutoff=51.0,
    )
    assert generated == ["pareto-frontier.svg", "catalog-ranking.svg"]
    for name in generated:
        root = ET.fromstring((charts_dir / name).read_text(encoding="utf-8"))
        assert root.tag.endswith("svg")
    multi_svg = importlib.import_module("optimizer_issue.charts")._render_multi_plan_comparison_svg(
        {"go": {"explanations": {"heavy": {"monthly_allowance": True, "quota_burn_pct": 25.0}}}}
    )
    assert ET.fromstring(multi_svg).tag.endswith("svg")


def test_main_requires_primary_input(capsys: pytest.CaptureFixture[str]) -> None:
    assert _MOD.parse_args([]).format_outcome == "unknown"
    assert _MOD.main([]) == 1
    assert "must be specified" in capsys.readouterr().err


def test_cli_subprocess_from_different_cwd(tmp_path: Path) -> None:
    """Running the renderer from outside the repo root works cleanly."""
    select_path = tmp_path / "select.json"
    select_path.write_text(json.dumps(_select_payload()), encoding="utf-8")
    rank_path = tmp_path / "rank.json"
    rank_path.write_text(json.dumps(_rank_payload(_rank_models())), encoding="utf-8")
    issue_out = tmp_path / "issue.md"
    analysis_out = tmp_path / "analysis.md"
    data_out = tmp_path / "data.md"
    charts_dir = tmp_path / "charts"
    res = subprocess.run(
        [
            sys.executable,
            str(_SCRIPT_PATH),
            "--select-json",
            str(select_path),
            "--rank-json",
            str(rank_path),
            "--charts-dir",
            str(charts_dir),
            "--output",
            str(issue_out),
            "--analysis-output",
            str(analysis_out),
            "--data-output",
            str(data_out),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert res.returncode == 0
    assert "Latest Tier Selections" in issue_out.read_text(encoding="utf-8")
    assert "- **Top Frontier Quality**: `88.5`" in analysis_out.read_text(encoding="utf-8")
    assert "All Data & Other Choices" in data_out.read_text(encoding="utf-8")
    assert "## Excluded models" not in data_out.read_text(encoding="utf-8")
    assert (charts_dir / "pareto-frontier.svg").is_file()


def test_every_rendered_output_shows_all_three_timestamps() -> None:
    payload = _select_payload(benchmark_source="aa_cache")
    rendered = (
        _MOD.render_issue_markdown(payload, _rank_models()),
        _MOD.render_analysis_markdown(payload, _rank_models()),
        _MOD.render_data_markdown(payload, _rank_models()),
        _MOD.render_optimizer_output_comment(select_payload=payload, status=0),
    )
    for text in rendered:
        assert "Generated: " in text
        assert "OpenCode data: " in text
        assert "Intelligence data: " in text
        for stamp in _STAMPS.values():
            assert stamp in text


def test_transient_exit_four_renders_as_unavailable(tmp_path: Path) -> None:
    """A transient AA outage is neutral: UNAVAILABLE with a NOTE, not a failure."""
    stderr = tmp_path / "select.err"
    stderr.write_text("BenchmarksUnavailableError: HTTP 429\n", encoding="utf-8")
    comment = _MOD.render_optimizer_output_comment(
        stderr_text=stderr, status=4, snapshot_payload={"metadata": {"benchmark_source": "none"}}
    )
    assert "**UNAVAILABLE** (transient AA failure, exit `4`)" in comment
    assert "> [!NOTE]" in comment and "> [!CAUTION]" not in comment
    assert "HTTP 429" in comment

    issue = _MOD.render_issue_markdown(_select_payload(), _rank_models(), pareto_status=4)
    assert (
        "- **Pareto**: **UNAVAILABLE** (transient Artificial Analysis failure, exit `4`)" in issue
    )
