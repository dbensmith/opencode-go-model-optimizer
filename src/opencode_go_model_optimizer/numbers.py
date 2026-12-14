"""Shared numeric coercion and infinity serialization helpers."""

import math
from typing import Any, TypeGuard

UNLIMITED = "unlimited"

_INF_STRINGS = frozenset({UNLIMITED, "inf", "+inf", "infinity"})


def parse_float(value: Any, *, default: float | None = None) -> float | None:
    """Parse a scalar float, rejecting booleans and returning ``default`` on failure."""
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(value)
    except ValueError, TypeError:
        return default


def finite_float(value: Any) -> float | None:
    """Return a finite float, or ``None`` for invalid or non-finite values."""
    result = parse_float(value)
    return result if result is not None and math.isfinite(result) else None


def is_number(value: Any) -> TypeGuard[int | float]:
    """Return True when ``value`` is an int or float (excluding bool)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def parse_int(value: Any, *, default: int | None = None) -> int | None:
    """Parse an int, truncating float-like values, or return ``default`` on failure."""
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(value)
    except ValueError, TypeError, OverflowError:
        try:
            return int(float(value))
        except ValueError, TypeError, OverflowError:
            return default


def positive_int(value: Any, default: int = 0) -> int:
    """Parse a positive int, or return ``default`` when missing/invalid/non-positive."""
    parsed = parse_int(value)
    return parsed if parsed is not None and parsed > 0 else default


def finite_float_or_zero(value: Any) -> float:
    """Return a finite float, or ``0.0`` for invalid or non-finite values."""
    return finite_float(value) or 0.0


def parse_inf_float(value: Any, *, default: float | None = None) -> float | None:
    """Parse a float, accepting unlimited/infinity aliases and preserving non-finite floats."""
    if isinstance(value, str) and value.strip().lower() in _INF_STRINGS:
        return float("inf")
    return parse_float(value, default=default)


def parse_allowance_map(value: Any) -> dict[str, float]:
    """Parse a per-plan allowance mapping, skipping unparseable entries."""
    if not isinstance(value, dict):
        return {}
    result: dict[str, float] = {}
    for k, v in value.items():
        converted = parse_inf_float(v)
        if converted is not None:
            result[str(k)] = converted
    return result


def parse_display_number(value: str | None) -> float | None:
    """Parse a rendered display number (``'2,640'``, ``'$200'``, ``'∞'``); None when unreadable."""
    if value is None:
        return None
    s = value.strip().replace(",", "").replace("$", "")
    if not s:
        return None
    if "∞" in s:
        return float("inf")
    return parse_inf_float(s)


def coerce_nested_float(value: Any) -> float | None:
    """Coerce a published catalogue price to a finite float, or ``None`` when unpublished."""
    if isinstance(value, dict):
        value = value.get("price")
    return finite_float(value)


def serialize_inf_float(value: float | None) -> float | str | None:
    """Serialize either float infinity as ``'unlimited'`` for JSON compliance."""
    if value is not None and isinstance(value, float) and math.isinf(value):
        return UNLIMITED
    return value


def json_multiplier(value: float | None) -> float | int | None:
    """Round an effective price multiplier for JSON."""
    return round(value, 4) if value is not None else None


def json_count(value: float) -> float | int | str:
    """Serialize a request estimate as a JSON number or 'unlimited'."""
    return UNLIMITED if math.isinf(value) else int(value) if value.is_integer() else value
