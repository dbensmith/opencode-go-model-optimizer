"""Tests for the shared published-timestamp helper."""

import re
from datetime import UTC, datetime, timedelta, timezone

import pytest

from opencode_go_model_optimizer.timestamps import (
    PROVENANCE_KEYS,
    ensure_utc,
    format_timestamp,
    now_iso,
    parse_timestamp,
    provenance,
    read_provenance,
)

_ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def test_format_timestamp_is_utc_second_precision_with_z():
    value = datetime(2026, 11, 28, 7, 0, 12, 987654, tzinfo=UTC)
    assert format_timestamp(value) == "2026-11-28T07:00:12Z"

    # Naive datetimes are UTC; non-UTC offsets are converted to UTC.
    assert format_timestamp(datetime(2026, 11, 28, 7, 0, 12)) == "2026-11-28T07:00:12Z"
    shifted = datetime(2026, 11, 28, 17, 0, 12, tzinfo=timezone(timedelta(hours=10)))
    assert format_timestamp(shifted) == "2026-11-28T07:00:12Z"
    assert _ISO_Z.fullmatch(format_timestamp(datetime.now(UTC))) is not None


def test_parse_timestamp_normalizes_to_utc():
    assert parse_timestamp("2026-11-28T07:00:12Z") == datetime(2026, 11, 28, 7, 0, 12, tzinfo=UTC)
    assert parse_timestamp("2026-11-28T07:00:12") == datetime(2026, 11, 28, 7, 0, 12, tzinfo=UTC)
    assert parse_timestamp("2026-11-28T17:00:12+10:00") == datetime(
        2026, 11, 28, 7, 0, 12, tzinfo=UTC
    )
    assert parse_timestamp(format_timestamp(datetime.now(UTC))) is not None
    with pytest.raises(ValueError):
        parse_timestamp("not-a-timestamp")


def test_provenance_keys_and_read_roundtrip():
    fixed = "2026-11-28T07:00:12Z"
    stamps = provenance("2026-11-28T07:00:10Z", None, generated_at=fixed)
    assert list(stamps) == list(PROVENANCE_KEYS)
    assert stamps == {
        "generated_at": fixed,
        "opencode_fetched_at": "2026-11-28T07:00:10Z",
        "intelligence_fetched_at": None,
    }
    assert read_provenance(stamps) == stamps
    assert "generated_at" in provenance()

    generated = provenance()["generated_at"]
    assert _ISO_Z.fullmatch(generated) is not None


def test_ensure_utc_naive_and_aware():
    naive = datetime(2026, 11, 28, 7, 0, 12)
    assert ensure_utc(naive) == datetime(2026, 11, 28, 7, 0, 12, tzinfo=UTC)
    assert ensure_utc(naive).tzinfo == UTC

    aware_utc = datetime(2026, 11, 28, 7, 0, 12, tzinfo=UTC)
    assert ensure_utc(aware_utc) == aware_utc

    shifted = datetime(2026, 11, 28, 17, 0, 12, tzinfo=timezone(timedelta(hours=10)))
    converted = ensure_utc(shifted)
    assert converted == datetime(2026, 11, 28, 7, 0, 12, tzinfo=UTC)
    assert converted.tzinfo == UTC
    assert format_timestamp(converted) == format_timestamp(shifted)


def test_now_iso():
    value = now_iso()
    assert value.endswith("Z")
    assert _ISO_Z.fullmatch(value) is not None
    assert parse_timestamp(value).tzinfo == UTC
