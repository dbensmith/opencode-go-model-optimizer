"""Tests for the generalized issue monitor (AA default and live modes)."""

import json
import re
from pathlib import Path

from tests.conftest import load_script

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "aa_failure_issue.py"
_MOD = load_script("aa_failure_issue", _SCRIPT)


class _Result:
    def __init__(self, stdout: str = "", returncode: int = 0, stderr: str = "") -> None:
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


def _record(
    monkeypatch,
    issue: list[dict] | None,
    *,
    label: str | None = None,
    list_result: _Result | None = None,
) -> list[tuple]:
    calls: list[tuple] = []

    def fake_gh(*args, body=None):
        calls.append((args, body))
        if args[:2] == ("issue", "list"):
            if list_result is not None:
                return list_result
            queried = args[args.index("--label") + 1] if "--label" in args else None
            if label is not None and queried != label:
                return _Result("[]")
            return _Result(json.dumps(issue or []))
        return _Result()

    monkeypatch.setattr(_MOD, "_gh", fake_gh)
    return calls


def _list_labels(calls: list[tuple]) -> list[str]:
    labels: list[str] = []
    for args, _body in calls:
        if args[:2] == ("issue", "list") and "--label" in args:
            labels.append(args[args.index("--label") + 1])
    return labels


def test_live_failure_opens_an_issue(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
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
    assert _list_labels(calls) == [_MOD.LIVE_LABEL]


def _started_from_body(body: str) -> str:
    match = re.search(r"^\*\*Started failing\*\*: (.+)$", body or "", flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def test_live_failure_create_stamps_started_and_update_preserves_it(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "failure")
    monkeypatch.setenv("LIVE_FAILURES", "FAILED tests/live/test_contract.py::test_x")
    monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/123")

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    created_body = creates[0][1]
    started = _started_from_body(created_body)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", started), started

    calls = _record(
        monkeypatch,
        [{"number": 9, "body": created_body, "url": "https://github.com/example/repo/issues/9"}],
        label=_MOD.LIVE_LABEL,
    )
    assert _MOD.main() == 0
    edits = [c for c in calls if c[0][:2] == ("issue", "edit")]
    assert len(edits) == 1
    assert _started_from_body(edits[0][1]) == started


def test_live_skipped_status_is_a_noop(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "skipped")

    assert _MOD.main() == 0
    assert [c for c in calls if c[0][:2] != ("issue", "list")] == []


def test_live_empty_status_with_failed_job_opens_issue(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "")
    monkeypatch.setenv("LIVE_JOB_RESULT", "failure")
    monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/333")

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert "live-tests job failed before reporting" in creates[0][1]


def test_live_empty_status_with_skipped_job_is_a_noop(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "")
    monkeypatch.setenv("LIVE_JOB_RESULT", "skipped")

    assert _MOD.main() == 0
    assert [c for c in calls if c[0][:2] != ("issue", "list")] == []


def test_live_failure_updates_the_single_issue(monkeypatch) -> None:
    issue = [
        {
            "number": 9,
            "body": "**Started failing**: 2026-11-28T00:00:00Z\nold body",
            "url": "https://github.com/example/repo/issues/9",
        }
    ]
    calls = _record(monkeypatch, issue, label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "failure")
    monkeypatch.setenv("LIVE_FAILURES", "FAILED tests/live/test_contract.py::test_y")
    monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/456")

    assert _MOD.main() == 0
    assert not any(c[0][:2] == ("issue", "create") for c in calls)
    edits = [c for c in calls if c[0][:2] == ("issue", "edit")]
    assert len(edits) == 1
    body = edits[0][1]
    assert "**Started failing**: 2026-11-28T00:00:00Z" in body
    assert "FAILED tests/live/test_contract.py::test_y" in body
    assert "https://github.com/example/repo/actions/runs/456" in body
    assert _list_labels(calls) == [_MOD.LIVE_LABEL]


def test_live_recovery_comments_and_closes(monkeypatch) -> None:
    issue = [{"number": 9, "body": "failing", "url": "https://github.com/example/repo/issues/9"}]
    calls = _record(monkeypatch, issue, label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "success")
    monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/789")

    assert _MOD.main() == 0
    kinds = [c[0][:2] for c in calls]
    assert ("issue", "comment") in kinds
    assert ("issue", "close") in kinds
    assert kinds.index(("issue", "comment")) < kinds.index(("issue", "close"))
    assert not any(c[0][:2] == ("label", "create") for c in calls)
    assert not any(c[0][:2] == ("issue", "edit") for c in calls)
    comment = next(c for c in calls if c[0][:2] == ("issue", "comment"))
    assert "https://github.com/example/repo/actions/runs/789" in comment[0][-1]
    assert _list_labels(calls) == [_MOD.LIVE_LABEL]


def test_live_healthy_without_an_issue_is_a_noop(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "success")

    assert _MOD.main() == 0
    assert [c for c in calls if c[0][:2] != ("issue", "list")] == []


def test_live_single_failure_lists_exactly_that_line(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "failure")
    monkeypatch.setenv("LIVE_FAILURES", "FAILED tests/live/test_contract.py::test_only")
    monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/111")

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert creates[0][1].count("FAILED tests/live/test_contract.py::test_only") == 1


def test_live_failure_with_empty_failures_still_opens(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "failure")
    monkeypatch.setenv("LIVE_FAILURES", "")
    monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/222")

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert "**Started failing**:" in creates[0][1]
    assert "https://github.com/example/repo/actions/runs/222" in creates[0][1]


def test_unknown_monitor_mode_is_a_visible_noop(monkeypatch, capsys) -> None:
    calls = _record(monkeypatch, [])
    monkeypatch.setenv("MONITOR_MODE", "liv")
    monkeypatch.setenv("BENCHMARK_SOURCE", "none")

    assert _MOD.main() == 0
    assert calls == []
    assert "unknown MONITOR_MODE" in capsys.readouterr().err


def test_live_mode_normalizes_case_and_whitespace(monkeypatch) -> None:
    for mode in ("LIVE", " live "):
        calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL)
        monkeypatch.setenv("MONITOR_MODE", mode)
        monkeypatch.setenv("LIVE_STATUS", "Failure")
        monkeypatch.setenv("LIVE_FAILURES", "FAILED tests/live/test_contract.py::test_x")
        monkeypatch.setenv("RUN_URL", "https://github.com/example/repo/actions/runs/123")

        assert _MOD.main() == 0
        assert len([c for c in calls if c[0][:2] == ("issue", "create")]) == 1


def test_explicit_aa_mode_is_unchanged(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LABEL)
    monkeypatch.setenv("MONITOR_MODE", "aa")
    monkeypatch.setenv("BENCHMARK_SOURCE", "none")
    monkeypatch.setenv("BENCHMARK_ERROR", "no Artificial Analysis benchmarks returned")

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert _MOD.LABEL in creates[0][0]
    assert _list_labels(calls) == [_MOD.LABEL]


def test_live_list_failure_aborts_without_creating(monkeypatch, capsys) -> None:
    for list_result in (_Result("", returncode=1, stderr="boom"), _Result("{not json")):
        calls = _record(monkeypatch, [], label=_MOD.LIVE_LABEL, list_result=list_result)
        monkeypatch.setenv("MONITOR_MODE", "live")
        monkeypatch.setenv("LIVE_STATUS", "failure")
        monkeypatch.setenv("LIVE_FAILURES", "FAILED tests/live/test_contract.py::test_x")

        assert _MOD.main() == 0
        assert not any(c[0][:2] == ("issue", "create") for c in calls)
    assert "not creating a duplicate issue" in capsys.readouterr().err


def test_aa_default_mode_is_unchanged(monkeypatch) -> None:
    calls = _record(monkeypatch, [], label=_MOD.LABEL)
    monkeypatch.delenv("MONITOR_MODE", raising=False)
    monkeypatch.setenv("BENCHMARK_SOURCE", "none")
    monkeypatch.setenv("BENCHMARK_ERROR", "no Artificial Analysis benchmarks returned")

    assert _MOD.main() == 0
    creates = [c for c in calls if c[0][:2] == ("issue", "create")]
    assert len(creates) == 1
    assert _MOD.TITLE in creates[0][0]
    assert _MOD.LABEL in creates[0][0]
    assert _list_labels(calls) == [_MOD.LABEL]


def test_live_list_ignores_issue_under_other_label(monkeypatch) -> None:
    # The canned issue sits under the AA label; a live-mode list query must
    # not see it, so the live run creates instead of editing the AA issue.
    issue = [{"number": 9, "body": "failing", "url": "https://github.com/example/repo/issues/9"}]
    calls = _record(monkeypatch, issue, label=_MOD.LABEL)
    monkeypatch.setenv("MONITOR_MODE", "live")
    monkeypatch.setenv("LIVE_STATUS", "failure")
    monkeypatch.setenv("LIVE_FAILURES", "FAILED tests/live/test_contract.py::test_x")

    assert _MOD.main() == 0
    assert _list_labels(calls) == [_MOD.LIVE_LABEL]
    assert len([c for c in calls if c[0][:2] == ("issue", "create")]) == 1
    assert not any(c[0][:2] == ("issue", "edit") for c in calls)
