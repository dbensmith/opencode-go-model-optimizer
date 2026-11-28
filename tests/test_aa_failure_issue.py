"""Tests for the AA-failure monitor issue helper."""

import importlib.util
import json
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "aa_failure_issue.py"
_SPEC = importlib.util.spec_from_file_location("aa_failure_issue", _SCRIPT)
assert _SPEC and _SPEC.loader
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class _Result:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.stdout = stdout
        self.returncode = returncode


def _record(monkeypatch, issue: list[dict] | None) -> list[tuple]:
    calls: list[tuple] = []

    def fake_gh(*args, body=None):
        calls.append((args, body))
        if args[:2] == ("issue", "list"):
            return _Result(json.dumps(issue or []))
        return _Result()

    monkeypatch.setattr(_MOD, "_gh", fake_gh)
    return calls


def test_stale_run_updates_the_single_issue(monkeypatch) -> None:
    issue = [
        {
            "number": 7,
            "body": "**Started failing**: 2026-11-28T00:00:00Z\nold body",
            "url": "https://github.com/example/repo/issues/7",
        }
    ]
    calls = _record(monkeypatch, issue)
    monkeypatch.setenv("BENCHMARK_SOURCE", "aa_stale")
    monkeypatch.setenv("BENCHMARK_ERROR", "Artificial Analysis returned HTTP 429")
    monkeypatch.setenv("INTELLIGENCE_FETCHED_AT", "2026-11-27T21:00:00Z")
    monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/123")

    assert _MOD.main() == 0
    assert any(c[0][:2] == ("label", "create") for c in calls)
    edits = [c for c in calls if c[0][:2] == ("issue", "edit")]
    assert len(edits) == 1
    body = edits[0][1]
    assert "**Started failing**: 2026-11-28T00:00:00Z" in body
    assert "Artificial Analysis returned HTTP 429" in body
    assert "https://github.com/example/repo/actions/runs/123" in body
    assert "2026-11-27T21:00:00Z" in body
    assert not any(c[0][:2] == ("issue", "create") for c in calls)


def test_no_aa_data_opens_an_issue(monkeypatch) -> None:
    calls = _record(monkeypatch, [])
    monkeypatch.setenv("BENCHMARK_SOURCE", "none")
    monkeypatch.setenv("BENCHMARK_ERROR", "no Artificial Analysis benchmarks returned")
    monkeypatch.delenv("INTELLIGENCE_FETCHED_AT", raising=False)
    monkeypatch.delenv("RUN_URL", raising=False)

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert _MOD.TITLE in creates[0][0]
    assert _MOD.LABEL in creates[0][0]
    assert "no AA data on the site" in creates[0][1]


def test_healthy_run_comments_and_closes(monkeypatch) -> None:
    issue = [{"number": 7, "body": "stale", "url": "https://github.com/example/repo/issues/7"}]
    calls = _record(monkeypatch, issue)
    monkeypatch.setenv("BENCHMARK_SOURCE", "aa_cache")

    assert _MOD.main() == 0
    assert any(c[0][:2] == ("issue", "comment") for c in calls)
    assert any(c[0][:2] == ("issue", "close") for c in calls)
    assert not any(c[0][:2] == ("issue", "edit") for c in calls)
    assert not any(c[0][:2] == ("label", "create") for c in calls)


def test_healthy_run_without_an_issue_is_a_noop(monkeypatch) -> None:
    calls = _record(monkeypatch, [])
    monkeypatch.setenv("BENCHMARK_SOURCE", "aa_live")
    assert _MOD.main() == 0
    assert [c for c in calls if c[0][:2] != ("issue", "list")] == []
