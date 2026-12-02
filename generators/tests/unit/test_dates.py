"""Unit tests for generators.core.dates."""

from __future__ import annotations

from datetime import UTC, date, datetime

from generators.core.dates import (
    format_date,
    format_datetime_utc,
    parse_date,
    parse_datetime,
    watermark_safe_date,
    watermark_safe_datetime,
)


def test_parse_date_accepts_date_string_and_datetime() -> None:
    assert parse_date("2024-12-31") == date(2024, 12, 31)
    assert parse_date("2024-12-31 23:00:00") == date(2024, 12, 31)
    assert parse_date(datetime(2024, 12, 31, 23, tzinfo=UTC)) == date(2024, 12, 31)
    assert parse_date(date(2024, 12, 31)) == date(2024, 12, 31)


def test_parse_datetime_utc() -> None:
    parsed = parse_datetime("2025-01-02 19:21:42.629833")
    assert parsed.tzinfo is not None
    assert parsed.utcoffset().total_seconds() == 0
    assert parsed.year == 2025 and parsed.microsecond == 629833


def test_watermark_safe_date_is_max_plus_one_day() -> None:
    assert watermark_safe_date("2024-12-31") == date(2025, 1, 1)
    assert watermark_safe_date(date(2024, 12, 31)) == date(2025, 1, 1)


def test_watermark_safe_date_none_uses_anchor() -> None:
    assert watermark_safe_date(None, anchor=date(2024, 1, 1)) == date(2024, 1, 2)


def test_only_late_arriving_goes_backwards() -> None:
    assert watermark_safe_date(
        "2025-01-02", late_arriving=True, backwards_days=3
    ) == date(2024, 12, 30)
    assert watermark_safe_date("2025-01-02", late_arriving=False) == date(2025, 1, 3)


def test_watermark_safe_datetime() -> None:
    assert watermark_safe_datetime("2025-01-02 19:21:42.629833") == datetime(
        2025, 1, 3, 19, 21, 42, 629833, tzinfo=UTC
    )
    assert (
        watermark_safe_datetime("2025-01-02 19:21:42.629833", late_arriving=True).day
        == 1
    )


def test_floor_raises_date_past_watermark() -> None:
    # source restored below the watermark: max(cursor) alone would go backwards
    assert watermark_safe_date("2024-12-31", floor="2025-01-03") == date(2025, 1, 4)
    assert watermark_safe_date("2025-01-05", floor="2025-01-03") == date(2025, 1, 6)
    assert watermark_safe_date(
        None, anchor=date(2024, 1, 1), floor="2025-01-03"
    ) == date(2025, 1, 4)
    assert watermark_safe_date("2024-12-31", floor=None) == date(2025, 1, 1)


def test_floor_raises_datetime_past_watermark() -> None:
    assert watermark_safe_datetime(
        "2024-12-31 10:00:00", floor="2025-01-06 10:30:00"
    ) == datetime(2025, 1, 7, 10, 30, 0, tzinfo=UTC)
    assert watermark_safe_datetime(
        "2025-01-07 10:30:00", floor="2025-01-06 10:30:00"
    ) == datetime(2025, 1, 8, 10, 30, 0, tzinfo=UTC)


def test_floor_ignored_when_late_arriving() -> None:
    assert watermark_safe_date(
        "2025-01-02", late_arriving=True, backwards_days=3, floor="2025-01-05"
    ) == date(2024, 12, 30)


def test_format_helpers() -> None:
    assert format_date(date(2025, 1, 3)) == "2025-01-03"
    out = format_datetime_utc(datetime(2025, 1, 3, 4, 5, 6, 7, tzinfo=UTC))
    assert out.startswith("2025-01-03 04:05:06.000007")
