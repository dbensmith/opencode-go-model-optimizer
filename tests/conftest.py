"""Shared pytest fixtures and test constants."""

import importlib.util
import json
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import patch

import httpx
import pytest

from opencode_go_model_optimizer.cli import main as _cli_main
from opencode_go_model_optimizer.ingest.artificial_analysis import norm_name
from opencode_go_model_optimizer.ingest.console import RequestProfiles
from opencode_go_model_optimizer.ingest.models import NormalizedModel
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

# Provenance stamps shared by formatter and renderer tests, named by their value set.
STAMPS_NOV10: dict[str, str | None] = {
    "generated_at": "2026-11-10T00:00:02Z",
    "opencode_fetched_at": "2026-11-10T00:00:00Z",
    "intelligence_fetched_at": "2026-11-09T23:00:00Z",
}
STAMPS_NOV28: dict[str, str | None] = {
    "generated_at": "2026-11-28T07:00:12Z",
    "opencode_fetched_at": "2026-11-28T07:00:10Z",
    "intelligence_fetched_at": "2026-11-27T21:00:00Z",
}
STAMPS_NOV10_NO_INTELLIGENCE: dict[str, str | None] = {
    "generated_at": "2026-11-10T00:00:02Z",
    "opencode_fetched_at": "2026-11-10T00:00:00Z",
    "intelligence_fetched_at": None,
}

_UNSET = object()


@contextmanager
def patched_sources(
    models: list[NormalizedModel],
    *,
    docs: str = "",
    models_dev: dict[str, Any] | None = None,
    aa_return: Any = _UNSET,
    aa_side_effect: Any = None,
    env: dict[str, str] | None = None,
) -> Iterator[None]:
    """Patch the snapshot fetchers used by ``fetch_and_build_snapshot``.

    ``fetch_aa_benchmarks`` is patched only when ``aa_return`` or ``aa_side_effect``
    is given. If both are given, ``aa_side_effect`` wins.

    ``env`` is a plain override dict merged over :func:`isolated_env` and applied
    with ``patch.dict(..., clear=True)``. Clearing matters: keyless cases must not
    inherit an ambient ``AA_API_KEY`` from the shell and hit the live AA API, while
    the isolated cache directory is preserved.
    """
    if aa_side_effect is not None:
        aa_patch = patch(
            "opencode_go_model_optimizer.ingest.snapshot.fetch_aa_benchmarks",
            side_effect=aa_side_effect,
        )
    elif aa_return is not _UNSET:
        aa_patch = patch(
            "opencode_go_model_optimizer.ingest.snapshot.fetch_aa_benchmarks",
            return_value=aa_return,
        )
    else:
        aa_patch = nullcontext()
    env_patch = (
        patch.dict(os.environ, isolated_env(**env), clear=True)
        if env is not None
        else nullcontext()
    )
    with (
        patch(
            "opencode_go_model_optimizer.ingest.snapshot.fetch_catalogue",
            return_value=models,
        ),
        patch("opencode_go_model_optimizer.ingest.snapshot.fetch_docs_mdx", return_value=docs),
        patch(
            "opencode_go_model_optimizer.ingest.snapshot.fetch_models_dev",
            return_value={} if models_dev is None else models_dev,
        ),
        aa_patch,
        env_patch,
    ):
        yield


def run_cli(capsys: pytest.CaptureFixture[str], *argv: str) -> str:
    """Run the CLI, assert success, and return stdout (stderr is discarded)."""
    rc = _cli_main(list(argv))
    assert rc == 0, f"CLI exited {rc} for argv={argv!r}"
    out, _err = capsys.readouterr()
    return out


def run_cli_capture(
    capsys: pytest.CaptureFixture[str], *argv: str, expect: int = 0
) -> tuple[str, str]:
    """Run the CLI, assert the exit code, and return ``(stdout, stderr)``."""
    rc = _cli_main(list(argv))
    assert rc == expect, f"CLI exited {rc}, expected {expect} for argv={argv!r}"
    return capsys.readouterr()


def run_cli_json(capsys: pytest.CaptureFixture[str], *argv: str) -> dict:
    """Run the CLI and parse its stdout as JSON."""
    return json.loads(run_cli(capsys, *argv))


def mock_http_client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    """Build an ``httpx.Client`` backed by an in-process mock transport."""
    return httpx.Client(transport=httpx.MockTransport(handler))


def load_script(name: str, path: Path) -> ModuleType:
    """Import a standalone script as a module without adding it to ``sys.path``."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def js_regex(pattern: str) -> re.Pattern[str]:
    """Compile a JS-style regex, translating named groups to Python syntax."""
    return re.compile(re.sub(r"\(\?<([a-zA-Z_][a-zA-Z0-9_]*)>", r"(?P<\1>", pattern))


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


@pytest.fixture
def snap_path(tmp_path: Path) -> Path:
    """Write the live snapshot fixture to a temporary path."""
    return create_temp_snapshot(tmp_path)


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path_factory, monkeypatch):
    """Keep the consumer-side snapshot cache out of the real home directory."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path_factory.mktemp("xdg-cache")))
