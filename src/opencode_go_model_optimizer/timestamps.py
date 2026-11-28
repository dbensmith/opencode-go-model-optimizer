"""ISO 8601 UTC helpers for the provenance timestamps published with every output."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

__all__ = [
    "PROVENANCE_KEYS",
    "format_age",
    "format_timestamp",
    "parse_timestamp",
    "provenance",
    "read_provenance",
]

PROVENANCE_KEYS = ("generated_at", "opencode_fetched_at", "intelligence_fetched_at")


def format_timestamp(value: datetime) -> str:
    """Format a datetime as ISO 8601 UTC, second precision, with a ``Z`` suffix."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO 8601 timestamp (``Z`` or numeric offset) into an aware UTC datetime."""
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def format_age(timestamp: str | None) -> str:
    """Human-readable age of an ISO timestamp (e.g. ``3d 4h``), or ``unknown``."""
    if not timestamp:
        return "unknown"
    try:
        then = parse_timestamp(timestamp)
    except ValueError:
        return "unknown"
    seconds = int((datetime.now(UTC) - then).total_seconds())
    days, rest = divmod(max(seconds, 0), 86400)
    hours, rest = divmod(rest, 3600)
    return f"{days}d {hours}h" if days else f"{hours}h {rest // 60}m"


def provenance(
    opencode_fetched_at: str | None = None,
    intelligence_fetched_at: str | None = None,
    *,
    generated_at: str | None = None,
) -> dict[str, str | None]:
    """Build the three published timestamps, defaulting ``generated_at`` to now."""
    return {
        "generated_at": generated_at or format_timestamp(datetime.now(UTC)),
        "opencode_fetched_at": opencode_fetched_at,
        "intelligence_fetched_at": intelligence_fetched_at,
    }


def read_provenance(payload: Mapping[str, Any]) -> dict[str, str | None]:
    """Read the three published timestamps from a formatter payload."""
    return {key: payload.get(key) for key in PROVENANCE_KEYS}
