"""Page chrome shared by every dashboard page."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from dashboard import config
from dashboard.domain.live import StateInfo, resolve_state
from dashboard.helpers.badges import status_badge


def now_ist() -> datetime:
    return datetime.now(tz=config.DISPLAY_TZ)


def format_ist(value: object, *, with_tz: bool = True) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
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
) -> None:
    info = state or resolve_state(
        demo=config.demo_enabled(),
        offline=offline,
        newest_at=newest_at,
        threshold_seconds=threshold_seconds,
        paused=paused,
    )
    st.title(title)
    st.caption(f"{subtitle} · {info.state.value}")
    as_of = now_ist().strftime(f"%Y-%m-%d %H:%M:%S {config.DISPLAY_TZ_LABEL}")
    left, right = st.columns([5, 1])
    left.caption(f"Data as of {as_of} · cache {config.CACHE_TTL_SECONDS}s")
    with right:
        status_badge(freshness_status, label=info.state.value)


def page(title: str, subtitle: str = "") -> None:
    """Backward-compatible page header."""
    page_header(title, subtitle)


def status_badge_html(color: str, label: str) -> None:
    st.markdown(
        f'<span style="color:{color};border:1px solid {color};border-radius:999px;padding:2px 8px;">{label}</span>',
        unsafe_allow_html=True,
    )


def status_line(text: str) -> None:
    st.caption(text)


def empty(message: str) -> None:
    st.info(message)


def error_state(message: str) -> None:
    st.error(message)


def active_filters_line(summary: str) -> None:
    st.caption(f"Filters: {summary}")


def how_to_read(source: str, text: str) -> None:
    with st.expander("How to read this"):
        st.caption(f"Source: {source}")
        st.markdown(text)
