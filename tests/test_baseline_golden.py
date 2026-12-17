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

WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "run-optimizer.yml"

EXPECTED_TIERS = {
    "heavy": "opencode-go/india-4",
    "balanced": "opencode-go/tango-free",
    "light": "opencode-go/tango-free",
    "free": "opencode-go/sierra-free",
}

PLAN_PAYLOAD_KEYS = {
    "excluded",
    "explanations",
    "fallbacks",
    "generated_at",
    "intelligence_fetched_at",
    "names",
    "opencode_fetched_at",
    "plan",
    "profiles",
    "settings",
    "snapshot",
    "tiers",
}

SETTINGS_KEYS = {
    "allow_free_training",
    "allow_global_region",
    "allow_paid_training",
    "at",
    "max_burn",
    "max_output_cost",
    "max_retention_days",
    "min_context",
    "min_output",
    "prefer",
    "price_basis",
    "profile",
    "require_zdr",
    "skip",
    "top_n",
    "weights",
}


def _workflow_publish_flags() -> tuple[str, ...]:
    """Derive the publish flags from the workflow's actual select invocation."""
    text = WORKFLOW_PATH.read_text()
    privacy_match = re.search(r"privacy_args=\(([^)]*)\)", text)
    assert privacy_match, "workflow privacy_args definition not found"
    privacy = tuple(privacy_match.group(1).split())
    select_match = re.search(
        r'select "\$\{snapshot_args\[@\]\}"\s+(.*?)\s*> out/site/select\.json',
        text,
        flags=re.DOTALL,
    )
    assert select_match, "workflow publish select invocation not found"
    flags: list[str] = []
    for token in select_match.group(1).split():
        if token == "\\":
            continue
        if token == '"${privacy_args[@]}"':
            flags.extend(privacy)
        else:
            flags.append(token)
    return tuple(flags)


def _publish_select(snap_path, capsys) -> dict:
    flags = _workflow_publish_flags()
    assert flags == PUBLISH_FLAGS
    return run_cli_json(capsys, "select", *flags, "--snapshot", str(snap_path))


def test_baseline_golden_tiers(snap_path, capsys):
    data = _publish_select(snap_path, capsys)
    assert data["schema_version"] == 1
    assert list(data["plans"]) == ["go", "go-plus", "go-teams"]
    assert data["tiers"] == EXPECTED_TIERS
    for plan, payload in data["plans"].items():
        assert payload["plan"] == plan
        assert payload["tiers"] == EXPECTED_TIERS
        assert set(payload) == PLAN_PAYLOAD_KEYS
        assert set(payload["profiles"]) == {"engineering", "fast", "general"}
        assert set(payload["settings"]) == SETTINGS_KEYS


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
