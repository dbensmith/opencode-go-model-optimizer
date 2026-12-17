"""Tests for the generalized issue monitor (AA default and live modes)."""

import json
from pathlib import Path

from tests.conftest import load_script

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "aa_failure_issue.py"
_MOD = load_script("aa_failure_issue", _SCRIPT)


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


def test_live_failure_opens_an_issue(monkeypatch) -> None:
    calls = _record(monkeypatch, [])
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "failure")
    monkeypatch.setenv("LIVE_FAILURES", "FAILED tests/live/test_contract.py::test_x")
    monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/123")

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert "live-contract-failure" in creates[0][0]
    assert "Live contract tests are failing" in creates[0][0]
    assert "FAILED tests/live/test_contract.py::test_x" in creates[0][1]
    assert "https://github.com/example/repo/actions/runs/123" in creates[0][1]


def test_live_skipped_status_is_a_noop(monkeypatch) -> None:
    calls = _record(monkeypatch, [])
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "skipped")

    assert _MOD.main() == 0
    assert [c for c in calls if c[0][:2] != ("issue", "list")] == []


def test_aa_default_mode_is_unchanged(monkeypatch) -> None:
    calls = _record(monkeypatch, [])
    monkeypatch.delenv("MONITOR_MODE", raising=False)
    monkeypatch.setenv("BENCHMARK_SOURCE", "none")
    monkeypatch.setenv("BENCHMARK_ERROR", "no Artificial Analysis benchmarks returned")

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert _MOD.TITLE in creates[0][0]
    assert _MOD.LABEL in creates[0][0]
