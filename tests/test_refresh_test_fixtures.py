"""Tests for scripts/refresh_test_fixtures.py snapshot URL resolution."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "refresh_test_fixtures.py"
_spec = importlib.util.spec_from_file_location("refresh_test_fixtures", _SCRIPT)
assert _spec is not None and _spec.loader is not None
refresh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(refresh)


@pytest.mark.parametrize(
    "remote",
    [
        "https://github.com/example/ogmo.git",
        "https://github.com/example/ogmo",
        "https://github.com/example/ogmo/",
        "git@github.com:example/ogmo.git",
        "ssh://git@github.com/example/ogmo.git",
    ],
)
def test_pages_snapshot_url_derives_owner_and_repo(remote: str) -> None:
    assert (
        refresh._pages_snapshot_url(remote)
        == "https://example.github.io/ogmo/snapshot.json"
    )


@pytest.mark.parametrize(
    "remote",
    [
        "https://gitlab.com/example/ogmo.git",
        "/local/path/to/ogmo",
        "",
    ],
)
def test_pages_snapshot_url_rejects_non_github_remotes(remote: str) -> None:
    assert refresh._pages_snapshot_url(remote) is None


def test_resolve_snapshot_url_prefers_explicit_then_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(refresh.SNAPSHOT_ENV_VAR, "https://env.example/snapshot.json")
    monkeypatch.setattr(refresh, "_git_remote_url", lambda: None)
    assert refresh.resolve_snapshot_url("https://arg.example/snapshot.json") == (
        "https://arg.example/snapshot.json"
    )
    assert refresh.resolve_snapshot_url() == "https://env.example/snapshot.json"


def test_resolve_snapshot_url_falls_back_to_origin_remote(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(refresh.SNAPSHOT_ENV_VAR, raising=False)
    monkeypatch.setattr(
        refresh, "_git_remote_url", lambda: "https://github.com/example/ogmo.git"
    )
    assert refresh.resolve_snapshot_url() == (
        "https://example.github.io/ogmo/snapshot.json"
    )


def test_resolve_snapshot_url_fails_loudly_without_any_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(refresh.SNAPSHOT_ENV_VAR, raising=False)
    monkeypatch.setattr(refresh, "_git_remote_url", lambda: None)
    with pytest.raises(SystemExit, match="cannot resolve the published snapshot URL"):
        refresh.resolve_snapshot_url()
