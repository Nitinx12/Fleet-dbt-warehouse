"""Provide the single reference clock for live and replay dashboard states."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from dashboard import config

_AS_OF = Path(__file__).resolve().parents[1] / "fixtures" / "_as_of.txt"


def now() -> datetime:
    """Return wall-clock UTC live, or the fixture snapshot time in demo mode."""
    if not config.demo_enabled():
        return datetime.now(tz=UTC)
    try:
        value = pd.Timestamp(_AS_OF.read_text(encoding="utf-8").strip())
    except (OSError, ValueError, TypeError):
        return datetime.now(tz=UTC)
    if value.tzinfo is None:
        value = value.tz_localize(UTC)
    return value.tz_convert(UTC).to_pydatetime()
