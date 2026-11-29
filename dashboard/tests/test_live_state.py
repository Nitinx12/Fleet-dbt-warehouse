"""Truthful live-state selection across every branch."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from dashboard import config
from dashboard.domain.live import LiveState, resolve_state
from dashboard.helpers.components import change_flag, refresh_caption, should_notify
from dashboard.helpers.live import refresh_interval

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


def test_demo_never_claims_live() -> None:
    info = resolve_state(
        demo=True,
        offline=True,
        paused=True,
        newest_at=NOW,
        threshold_seconds=60,
        now=NOW,
    )
    assert info.state == LiveState.REPLAY
    assert info.caption == "Recorded data, not live"


def test_offline_wins_over_pause_and_freshness() -> None:
    info = resolve_state(
        demo=False,
        offline=True,
        paused=True,
        newest_at=NOW,
        threshold_seconds=60,
        now=NOW,
    )
    assert info.state == LiveState.OFFLINE


def test_pause_wins_over_freshness() -> None:
    info = resolve_state(
        demo=False,
        paused=True,
        newest_at=NOW - timedelta(hours=5),
        threshold_seconds=60,
        now=NOW,
    )
    assert info.state == LiveState.PAUSED


def test_live_requires_new_data_within_threshold() -> None:
    info = resolve_state(
        demo=False, newest_at=NOW - timedelta(seconds=12), threshold_seconds=60, now=NOW
    )
    assert info.state == LiveState.LIVE
    assert info.age_seconds == 12


def test_old_data_is_stale_not_live() -> None:
    info = resolve_state(
        demo=False, newest_at=NOW - timedelta(hours=3), threshold_seconds=60, now=NOW
    )
    assert info.state == LiveState.STALE
    assert info.age_seconds is not None and info.age_seconds > 60


def test_missing_data_and_missing_threshold_are_stale() -> None:
    assert (
        resolve_state(demo=False, newest_at=None, threshold_seconds=60, now=NOW).state
        == LiveState.STALE
    )
    assert (
        resolve_state(demo=False, newest_at=NOW, threshold_seconds=None, now=NOW).state
        == LiveState.STALE
    )


def test_auto_refresh_only_for_real_unpaused_pages() -> None:
    assert refresh_interval(demo=True) is None
    assert refresh_interval(paused=True, demo=False) is None
    assert (
        refresh_interval(paused=False, demo=False)
        == f"{config.REALTIME_FRAGMENT_SECONDS}s"
    )


def test_refresh_caption_uses_cache_timestamp() -> None:
    seen, remaining, absolute = refresh_caption(
        NOW - timedelta(seconds=18), config.CACHE_TTL_SECONDS, now=NOW
    )
    assert seen == "18 s ago"
    assert remaining == f"Next refresh in {config.CACHE_TTL_SECONDS - 18} s"
    assert "2026" in absolute


def test_change_highlights_and_toasts_dedupe() -> None:
    assert not change_flag(None, "80", enabled=True)
    assert change_flag("70%", "80%", enabled=True)
    assert not change_flag("70%", "80%", enabled=False)
    assert should_notify(None, "failed")
    assert not should_notify("failed", "failed")
