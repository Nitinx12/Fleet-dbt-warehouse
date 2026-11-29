"""Page chrome shared by every dashboard page."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from dashboard import config
from dashboard.domain.live import StateInfo, resolve_state
from dashboard.helpers import components


def page_header(
    title: str,
    subtitle: str,
    *,
    freshness_status: str = "unknown",
    state: StateInfo | None = None,
    offline: bool = False,
    newest_at: datetime | None = None,
    threshold_seconds: float | None = None,
    paused: bool = False,
    updated_at: datetime | None = None,
    cache_seconds: int | None = None,
    page_key: str | None = None,
    show_pause: bool = False,
) -> None:
    updated_at = updated_at or st.session_state.get("_active_page_read_at")
    info = state or resolve_state(
        demo=config.demo_enabled(),
        offline=offline,
        newest_at=newest_at,
        threshold_seconds=threshold_seconds,
        paused=paused,
    )
    components.header(
        title,
        subtitle,
        state=info,
        updated_at=updated_at,
        cache_seconds=cache_seconds or config.CACHE_TTL_SECONDS,
        page_key=page_key or title.lower().replace(" ", "_"),
        show_pause=show_pause,
        paused=paused,
    )


def page(title: str, subtitle: str = "") -> None:
    """Backward-compatible page header."""
    page_header(title, subtitle)


def status_badge_html(color: str, label: str) -> None:
    components.state_pill(label, label)


def status_line(text: str) -> None:
    if text:
        st.caption(text)


def empty(message: str) -> None:
    components.empty_state(message)


def error_state(message: str, *, reason: str | None = None) -> None:
    components.error_state(message, reason=reason)


def active_filters_line(summary: str) -> None:
    if summary:
        st.caption(f"Filters: {summary}")


def how_to_read(source: str, text: str) -> None:
    with components.section_card("How to read", subtitle=f"Source: {source}"):
        if text:
            st.markdown(text)
