"""Shared on-disk cache helpers."""

import json
import os
from pathlib import Path
from typing import Any

from opencode_go_model_optimizer.constants import PROG
from opencode_go_model_optimizer.ingest.http import atomic_write_text


def get_cache_dir() -> Path:
    """Return the application cache directory, honoring ``XDG_CACHE_HOME``."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / PROG


def cache_path(filename: str) -> Path:
    """Return the cache path for ``filename`` inside the application cache directory."""
    return get_cache_dir() / filename


def read_json_object(path: Path) -> dict[str, Any] | None:
    """Read a JSON object, returning ``None`` for missing or invalid files."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def read_versioned_json(path: Path, version: int) -> dict[str, Any] | None:
    """Read a JSON object only when its ``schema_version`` matches ``version``."""
    payload = read_json_object(path)
    return payload if payload is not None and payload.get("schema_version") == version else None


def write_cache_text(path: Path, content: str) -> Path | None:
    """Atomically write cache content, returning ``None`` on filesystem errors."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, content)
    except OSError:
        return None
    return path


def write_cache_json(path: Path, payload: Any) -> Path | None:
    """Serialize ``payload`` as JSON and write it to the cache, returning ``None`` on errors."""
    return write_cache_text(path, json.dumps(payload))
