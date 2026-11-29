"""Formatting helpers for dashboard values."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from dashboard import config
from dashboard.helpers.clock import now


def duration_seconds(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)) or pd.isna(value):
        return "–"
    try:
        raw = float(value)
    except (TypeError, ValueError):
        return "–"
    if not pd.notna(raw) or raw < 0:
        return "–"
    seconds = int(raw)
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days:
        return f"{days} d {hours} h"
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def count(value: object) -> str:
    if value is None or pd.isna(value):
        return "–"
    return f"{int(float(value)):,}"


def pct(value: object, *, decimals: int = 1) -> str:
    if value is None or pd.isna(value):
        return "–"
    return f"{float(value):.{decimals}f}%"


def now_ist() -> datetime:
    return now().astimezone(config.DISPLAY_TZ)


def format_ist(value: object, *, with_tz: bool = True) -> str:
    if value is None or pd.isna(value):
        return "-"
    try:
        ts = pd.Timestamp(value)
    except (ValueError, TypeError):
        return "-"
    if pd.isna(ts):
        return "-"
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    ts = ts.tz_convert(config.DISPLAY_TZ)
    fmt = "%Y-%m-%d %H:%M" + (f" {config.DISPLAY_TZ_LABEL}" if with_tz else "")
    return ts.strftime(fmt)


def format_age(seconds: float | None) -> str:
    if seconds is None or pd.isna(seconds):
        return "age unknown"
    value = max(0, int(seconds))
    if value < 5:
        return "just now"
    if value < 60:
        return f"{value} s ago"
    if value < 3600:
        return f"{value // 60} min ago"
    if value < 86400:
        return f"{value // 3600} h ago"
    return f"{value // 86400} d ago"
