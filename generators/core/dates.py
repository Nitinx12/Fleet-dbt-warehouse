"""Watermark-safe date helpers; only `late_arriving` goes backwards."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

DATE_FMT = "%Y-%m-%d"
# Mongo cursor strings look like '2025-01-02 19:21:42.629833'.
TS_FMTS = (
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f%z",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%SZ",
)


def parse_date(value: str | date | datetime) -> date:
    """Parse a date-ish value to `date`."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in (DATE_FMT, *TS_FMTS):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return datetime.fromisoformat(text).date()


def parse_datetime(value: str | datetime) -> datetime:
    """Parse a timestamp to timezone-aware UTC."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    text = str(value).strip()
    for fmt in TS_FMTS:
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            continue
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def format_date(value: date) -> str:
    """ISO date."""
    return value.strftime(DATE_FMT)


def format_datetime_utc(value: datetime) -> str:
    """ISO-8601 UTC with space separator (matches source style)."""
    aware = value if value.tzinfo else value.replace(tzinfo=UTC)
    return aware.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


def watermark_safe_date(
    max_cursor: str | date | datetime | None,
    *,
    late_arriving: bool = False,
    backwards_days: int = 1,
    anchor: date | None = None,
    floor: str | date | datetime | None = None,
) -> date:
    """max(MAX(cursor), floor)+1 day; only late_arriving goes backwards."""
    if max_cursor is None or (isinstance(max_cursor, str) and not max_cursor.strip()):
        base = anchor or date(2020, 1, 1)
    else:
        base = parse_date(max_cursor)
    if late_arriving:
        return base - timedelta(days=backwards_days)
    if floor is not None and not (isinstance(floor, str) and not floor.strip()):
        base = max(base, parse_date(floor))
    return base + timedelta(days=1)


def watermark_safe_datetime(
    max_cursor: str | datetime | None,
    *,
    late_arriving: bool = False,
    backwards_days: int = 1,
    anchor: datetime | None = None,
    floor: str | date | datetime | None = None,
) -> datetime:
    """max(MAX(cursor), floor)+1 day as UTC; only late_arriving goes backwards."""
    if max_cursor is None or (isinstance(max_cursor, str) and not max_cursor.strip()):
        base = anchor or datetime(2020, 1, 1, tzinfo=UTC)
    else:
        base = parse_datetime(max_cursor)
    if late_arriving:
        return base - timedelta(days=backwards_days)
    if floor is not None and not (isinstance(floor, str) and not floor.strip()):
        base = max(base, parse_datetime(floor))
    return base + timedelta(days=1)
