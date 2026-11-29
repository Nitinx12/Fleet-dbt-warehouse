"""Auto-refresh cadence helpers for realtime pages."""

from __future__ import annotations

from dashboard import config


def refresh_interval(*, paused: bool = False, demo: bool | None = None) -> str | None:
    """Return the fragment cadence only for real, unpaused data."""
    replay = config.demo_enabled() if demo is None else demo
    if paused or replay:
        return None
    return f"{config.REALTIME_FRAGMENT_SECONDS}s"
