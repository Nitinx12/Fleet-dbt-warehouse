"""Truthful connection and freshness state for the dashboard header."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from dashboard.helpers.clock import now as dashboard_now


class LiveState(StrEnum):
    LIVE = "LIVE"
    STALE = "STALE"
    OFFLINE = "OFFLINE"
    REPLAY = "REPLAY"
    PAUSED = "PAUSED"


@dataclass(frozen=True)
class StateInfo:
    state: LiveState
    caption: str
    age_seconds: float | None


def resolve_state(
    *,
    demo: bool,
    offline: bool = False,
    newest_at: datetime | None = None,
    threshold_seconds: float | None = None,
    now: datetime | None = None,
    paused: bool = False,
) -> StateInfo:
    """Resolve the only state the header and page subtitle may display."""
    if demo:
        return StateInfo(LiveState.REPLAY, "Recorded data, not live", None)
    if offline:
        return StateInfo(
            LiveState.OFFLINE, "Read unavailable; showing no new data", None
        )
    if paused:
        return StateInfo(
            LiveState.PAUSED, "Auto-refresh paused; data is not advancing", None
        )

    if newest_at is None:
        return StateInfo(
            LiveState.STALE, "No recent data to establish live state", None
        )
    reference = now or dashboard_now()
    if newest_at.tzinfo is None:
        newest_at = newest_at.replace(tzinfo=reference.tzinfo)
    age = max(0.0, (reference - newest_at).total_seconds())
    if threshold_seconds is None or threshold_seconds <= 0:
        return StateInfo(LiveState.STALE, "Freshness threshold unavailable", age)
    if age <= threshold_seconds:
        return StateInfo(
            LiveState.LIVE, "Newest data is within the freshness threshold", age
        )
    return StateInfo(
        LiveState.STALE, "Newest data is past the freshness threshold", age
    )
