"""Truthful live-state selection across every branch."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from dashboard.domain.live import LiveState, resolve_state

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def test_demo_never_claims_live() -> None:
    info = resolve_state(demo=True, offline=True, paused=True, newest_at=NOW, threshold_seconds=60, now=NOW)
    assert info.state == LiveState.REPLAY
    assert info.caption == "Recorded data, not live"


def test_offline_wins_over_pause_and_freshness() -> None:
    info = resolve_state(demo=False, offline=True, paused=True, newest_at=NOW, threshold_seconds=60, now=NOW)
    assert info.state == LiveState.OFFLINE


def test_pause_wins_over_freshness() -> None:
    info = resolve_state(demo=False, paused=True, newest_at=NOW - timedelta(hours=5), threshold_seconds=60, now=NOW)
    assert info.state == LiveState.PAUSED


def test_live_requires_new_data_within_threshold() -> None:
    info = resolve_state(demo=False, newest_at=NOW - timedelta(seconds=12), threshold_seconds=60, now=NOW)
    assert info.state == LiveState.LIVE
    assert info.age_seconds == 12


def test_old_data_is_stale_not_live() -> None:
    info = resolve_state(demo=False, newest_at=NOW - timedelta(hours=3), threshold_seconds=60, now=NOW)
    assert info.state == LiveState.STALE
    assert info.age_seconds is not None and info.age_seconds > 60


def test_missing_data_and_missing_threshold_are_stale() -> None:
    assert resolve_state(demo=False, newest_at=None, threshold_seconds=60, now=NOW).state == LiveState.STALE
    assert resolve_state(demo=False, newest_at=NOW, threshold_seconds=None, now=NOW).state == LiveState.STALE
