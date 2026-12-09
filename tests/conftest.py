"""Shared pytest fixtures and test constants."""

import json
import os
from pathlib import Path

import pytest

from opencode_go_model_optimizer.ingest.artificial_analysis import norm_name
from opencode_go_model_optimizer.ingest.console import RequestProfiles
from opencode_go_model_optimizer.ingest.snapshot import (
    load_snapshot,
    save_snapshot,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
MDX_TEXT = (FIXTURES_DIR / "go_docs.mdx").read_text(encoding="utf-8")
CATALOGUE_HTTP_DATA = json.loads((FIXTURES_DIR / "catalogue_http.json").read_text(encoding="utf-8"))

TEST_CONSOLE_PROFILES = RequestProfiles(
    default=(800, 65_000, 250),
    by_model={"test-model": (1_000, 50_000, 200)},
    source_url="test://console",
)

# Synthetic AA scores preserve the fixture's established tier picks while exercising Pareto.
SYNTHETIC_AA_BENCHMARKS = {
    norm_name(name): benchmarks
    for name, benchmarks in {
        "Alpha Max": {"iq": 100.0, "engineering": 95.0},
        "Theta Pro": {"iq": 55.0, "engineering": 50.0},
        "Zeta Pro": {"iq": 60.0, "engineering": 55.0},
        "Beta Flash 1101": {"iq": 40.0, "engineering": 35.0},
        "Beta Pro": {"iq": 80.0, "engineering": 75.0},
        "Gamma-Flash": {"iq": 30.0, "engineering": 25.0},
        "Gamma Prime": {"iq": 45.0, "engineering": 40.0},
        "Eta Flash": {"iq": 25.0, "engineering": 20.0},
        "Lambda Contributor": {"iq": 35.0, "engineering": 30.0},
        "Omega Preview": {"iq": 20.0, "engineering": 15.0},
    }.items()
}


@pytest.fixture(autouse=True)
def _stub_console_profiles(monkeypatch):
    """Never hit the real console from offline tests."""
    monkeypatch.setattr(
        "opencode_go_model_optimizer.ingest.snapshot.fetch_console_profiles",
        lambda *args, **kwargs: TEST_CONSOLE_PROFILES,
    )


def isolated_env(**values: str) -> dict[str, str]:
    """Env overrides for ``patch.dict(clear=True)`` that keep the isolated cache dir."""
    return {"XDG_CACHE_HOME": os.environ.get("XDG_CACHE_HOME", ""), **values}


def create_temp_snapshot(tmp_path: Path) -> Path:
    """Create a temporary snapshot file from the renamed live fixture.

    The fixture is a renamed copy of a published live snapshot (see
    ``scripts/refresh_test_fixtures.py``): real prices, allowances, AA scores
    and request estimates under fictional model names.
    """
    snap = load_snapshot(FIXTURES_DIR / "live_snapshot.json")
    snap_path = tmp_path / "snapshot.json"
    save_snapshot(snap, snap_path)
    return snap_path


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path_factory, monkeypatch):
    """Keep the consumer-side snapshot cache out of the real home directory."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path_factory.mktemp("xdg-cache")))
