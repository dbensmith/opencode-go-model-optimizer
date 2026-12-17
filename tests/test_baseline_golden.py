"""Offline baseline golden locking the pre-v0.2 published select shape (SC4).

The golden runs ``select`` with the publish flags from
``.github/workflows/run-optimizer.yml`` against the frozen ``snap_path``
fixture (``tests/fixtures/live_snapshot.json`` via ``tests/conftest.py``), so
live catalogue drift cannot move it. Refreshing the fixture is a deliberate
reviewed change that must update these expectations in the same commit.
"""

import re
import tomllib
from pathlib import Path

from tests.conftest import run_cli_json

REPO_ROOT = Path(__file__).resolve().parents[1]

PUBLISH_FLAGS = (
    "--all-profiles",
    "--format",
    "json",
    "--explain",
    "--top-n",
    "3",
    "--allow-global-region",
    "--allow-free-training",
)


def _publish_select(snap_path, capsys) -> dict:
    return run_cli_json(capsys, "select", *PUBLISH_FLAGS, "--snapshot", str(snap_path))


def test_baseline_golden_tiers(snap_path, capsys):
    data = _publish_select(snap_path, capsys)
    assert data["schema_version"] == 1
    assert list(data["plans"]) == ["go", "go-plus", "go-teams"]
    go_tiers = data["plans"]["go"]["tiers"]
    assert go_tiers["heavy"] == "opencode-go/india-4"
    assert go_tiers["balanced"] == "opencode-go/tango-free"
    assert go_tiers["light"] == "opencode-go/tango-free"
    assert go_tiers["free"] == "opencode-go/sierra-free"
    assert data["tiers"] == go_tiers
    for plan, payload in data["plans"].items():
        assert payload["plan"] == plan
        assert set(payload["tiers"]) == {"heavy", "balanced", "light", "free"}


def test_baseline_golden_key_set_lock(snap_path, capsys):
    data = _publish_select(snap_path, capsys)
    assert set(data) == {
        "excluded",
        "explanations",
        "fallbacks",
        "generated_at",
        "intelligence_fetched_at",
        "names",
        "opencode_fetched_at",
        "plan",
        "plans",
        "profiles",
        "schema_version",
        "settings",
        "snapshot",
        "tiers",
    }


def test_runtime_dependencies_lock():
    with (REPO_ROOT / "pyproject.toml").open("rb") as fh:
        dependencies = tomllib.load(fh)["project"]["dependencies"]
    names = set()
    for dep in dependencies:
        match = re.match(r"[A-Za-z0-9_.-]+", dep)
        assert match, f"unparseable dependency specifier: {dep!r}"
        names.add(match.group(0))
    assert names == {"httpx", "pydantic"}
