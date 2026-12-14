"""Refresh tests/fixtures/live_snapshot.json from the published snapshot.

Downloads the live Pages snapshot (or reads a local file with ``--input``),
renames every model to a fictional NATO-alphabet identifier, scrubs privacy
notes and source provenance, and writes the renamed snapshot as test data.
Prices, allowances, limits, AA scores, categories, and request estimates are
copied verbatim so behavior tests exercise real catalogue shapes. Renaming
fails loudly on unmapped models so new catalogue entries get named here.
"""

import argparse
import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

OUT_PATH = Path(__file__).parent.parent / "tests" / "fixtures" / "live_snapshot.json"
REPO_ROOT = Path(__file__).parent.parent
SNAPSHOT_ENV_VAR = "OGMO_SNAPSHOT_URL"
_REMOTE_RE = re.compile(
    r"(?:github\.com[:/]|ssh://git@github\.com/)(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


def _pages_snapshot_url(remote_url: str) -> str | None:
    """Map a GitHub ``origin`` URL to its published snapshot URL, if derivable."""
    match = _REMOTE_RE.search(remote_url.strip())
    if not match:
        return None
    return f"https://{match['owner']}.github.io/{match['repo']}/snapshot.json"


def _git_remote_url() -> str | None:
    try:
        result = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    url = result.stdout.strip()
    return url or None


def resolve_snapshot_url(explicit: str | None = None) -> str:
    """Resolve the published snapshot URL without hardcoding an owner.

    Precedence: ``--url``, then ``$OGMO_SNAPSHOT_URL``, then the Pages URL
    derived from this checkout's ``origin`` remote. A custom Pages domain
    cannot be derived from the remote; pass it via ``--url``/the env var.
    The derived URL may redirect to the canonical custom-domain URL; set
    ``$OGMO_SNAPSHOT_URL`` to that canonical URL to skip the redirect.
    """
    if explicit:
        return explicit
    env_url = os.environ.get(SNAPSHOT_ENV_VAR, "").strip()
    if env_url:
        return env_url
    remote_url = _git_remote_url()
    derived = _pages_snapshot_url(remote_url) if remote_url else None
    if derived:
        return derived
    raise SystemExit(
        "cannot resolve the published snapshot URL: pass --url, set "
        f"{SNAPSHOT_ENV_VAR}, or run inside a checkout whose 'origin' remote "
        "is a github.com URL"
    )

# Real model ID -> (fictional ID, fictional display name).
RENAMES: dict[str, tuple[str, str]] = {
    "deepseek-v4.1-flash": ("alpha-flash", "Alpha Flash"),
    "deepseek-v4-pro": ("alpha-pro", "Alpha Pro"),
    "glm-5.3": ("bravo-5.3", "Bravo 5.3"),
    "grok-4.7": ("charlie-4.7", "Charlie 4.7"),
    "muse-spark-1.2-contributor": ("delta-contributor", "Delta Contributor"),
    "muse-spark-1.3-contributor": ("delta-plus-contributor", "Delta Plus Contributor"),
    "glm-5.3-flash": ("bravo-flash", "Bravo Flash"),
    "gpt-5.6-luna": ("echo-5.6-luna", "Echo 5.6 Luna"),
    "gpt-6-luna": ("echo-6-luna", "Echo 6 Luna"),
    "claude-haiku-5-5": ("foxtrot-5.5", "Foxtrot 5.5"),
    "kimi-k3": ("golf-3", "Golf 3"),
    "mimo-v2.6-flash": ("hotel-flash", "Hotel Flash"),
    "mimo-v2.6-pro": ("hotel-pro", "Hotel Pro"),
    "minimax-m3": ("india-3", "India 3"),
    "minimax-m3.1-flash": ("india-3.1-flash", "India 3.1 Flash"),
    "qwen3.8-max": ("juliet-3.8-max", "Juliet 3.8 Max"),
    "qwen3.8-flash": ("juliet-3.8-flash", "Juliet 3.8 Flash"),
    "qwen3.7-plus": ("juliet-3.7-plus", "Juliet 3.7 Plus"),
    "kimi-k3.1-pro": ("golf-pro", "Golf Pro"),
    "iceman-contributor-free": ("kilo-free", "Kilo Free"),
    "gemini-4-argon": ("lima-argon", "Lima Argon"),
    "hy4": ("mike-4", "Mike 4"),
    "qwen4-max": ("juliet-4-max", "Juliet 4 Max"),
    "longcat-2.5": ("november-2.5", "November 2.5"),
    "step-5": ("oscar-5", "Oscar 5"),
    "jev-1.14": ("papa-1.14", "Papa 1.14"),
    "gemini-decision-1": ("lima-decision", "Lima Decision"),
    "gpt-6-luna-decision": ("echo-decision", "Echo Decision"),
    "text-embedding-3-small": ("quebec-embedding", "Quebec Embedding"),
    "qwen3-embedding-8b": ("juliet-embedding", "Juliet Embedding"),
    "gemini-embedding-2": ("lima-embedding", "Lima Embedding"),
    "hy4-flash": ("mike-flash", "Mike Flash"),
    "beam-contributor": ("romeo-contributor", "Romeo Contributor"),
    "glm-5.4": ("bravo-5.4", "Bravo 5.4"),
    "minimax-m4": ("india-4", "India 4"),
    "subq-savant-1.4-free": ("sierra-free", "Sierra Free"),
    "muse-ember-1.1-free": ("tango-free", "Tango Free"),
}


def _load_source(path: str | None, url: str | None = None) -> dict:
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    with urllib.request.urlopen(resolve_snapshot_url(url), timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def rename_snapshot(snapshot: dict) -> dict:
    """Return a renamed deep copy of a published snapshot payload."""
    renamed = json.loads(json.dumps(snapshot))
    for model in renamed["models"]:
        real_id = model["id"]
        if real_id not in RENAMES:
            raise KeyError(f"no fictional rename for live model {real_id!r}; add it to RENAMES")
        new_id, new_name = RENAMES[real_id]
        model["id"] = new_id
        model["name"] = new_name
        model["full_id"] = f"opencode-go/{new_id}"
        model["canonical_id"] = ""
        privacy = model.get("privacy")
        if privacy is not None:
            privacy["note"] = None
    # Warnings embed model IDs (and occasionally names); rename longest first.
    replacements = sorted(
        ((real, RENAMES[real][0]) for real in RENAMES),
        key=lambda pair: -len(pair[0]),
    )
    renamed["warnings"] = [
        _replace_text(warning, replacements) for warning in renamed.get("warnings", [])
    ]
    metadata = renamed.get("metadata") or {}
    metadata["sources"] = {}
    renamed["metadata"] = metadata
    return renamed


def _replace_text(text: str, replacements: list[tuple[str, str]]) -> str:
    for real, fictional in replacements:
        text = text.replace(real, fictional)
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", help="Local snapshot.json to rename (default: download)")
    parser.add_argument(
        "--url",
        help=(
            "Published snapshot URL to download (default: "
            f"${SNAPSHOT_ENV_VAR}, else the Pages URL derived from the origin remote)"
        ),
    )
    parser.add_argument("--out", default=str(OUT_PATH), help="Output fixture path")
    args = parser.parse_args(argv)

    renamed = rename_snapshot(_load_source(args.input, args.url))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(renamed, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(renamed['models'])} renamed models)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
