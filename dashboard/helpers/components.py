"""Reusable dashboard components; every data-derived HTML value is escaped."""

from __future__ import annotations

import html
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from math import isfinite

import streamlit as st

from dashboard import config
from dashboard.domain.live import LiveState, StateInfo
from dashboard.domain.status import normalize_status
from dashboard.helpers.charts import sparkline
from dashboard.helpers.format import format_age, format_ist, now_ist
from dashboard.helpers.theme import STATUS_LABELS, token_set


def escape(value: object) -> str:
    return html.escape(str(value), quote=True)


def _token(name: str) -> str:
    return token_set()[name]


_STATE_COLORS = {
    "live": "ok",
    "offline": "fail",
    "paused": "warn",
    "stale": "warn",
    "running": "info",
}


def state_pill_html(status: object, label: str | None = None) -> str:
    key = normalize_status(status)
    tokens = token_set()
    color_key = _STATE_COLORS.get(key, key)
    color = tokens.get(color_key, tokens["unknown"])
    tint = tokens.get(f"{color_key}_bg", tokens["unknown_bg"])
    text = escape(label or STATUS_LABELS.get(key, key.upper()))
    dot = "fw-live-dot" if key == "live" else ""
    return (
        f'<span class="fw-state-pill" style="--fw-bg-tint:{tint};--fw-dot-color:{color}">'
        f'<span class="fw-dot {dot}"></span>{text}</span>'
    )


def state_pill(status: object, label: str | None = None) -> None:
    st.markdown(state_pill_html(status, label), unsafe_allow_html=True)


def refresh_caption(
    updated_at: datetime | None,
    cache_seconds: int,
    *,
    now: datetime | None = None,
) -> tuple[str, str, str]:
    """Turn the real cache timestamp into Updated, Next refresh and tooltip text."""
    if updated_at is None:
        return "not read", "refresh pending", "no successful read"
    current = now or now_ist()
    age = max(0.0, (current - updated_at).total_seconds())
    left = max(0, int(cache_seconds - age))
    return (
        format_age(age),
        f"Next refresh in {left} s" if left else "Refresh due",
        format_ist(updated_at),
    )


def change_flag(previous: object, value: object, *, enabled: bool = True) -> bool:
    return enabled and previous is not None and previous != value


def should_notify(seen: object, message: str) -> bool:
    return seen != message


def notify_once(key: str, message: str) -> None:
    if config.demo_enabled():
        return
    state_key = f"_fw_toast_{key}"
    if should_notify(st.session_state.get(state_key), message):
        st.toast(message)
        st.session_state[state_key] = message


def clear_notice(key: str) -> None:
    st.session_state.pop(f"_fw_toast_{key}", None)


def header(
    title: str,
    purpose: str,
    *,
    state: StateInfo,
    updated_at: datetime | None,
    cache_seconds: int,
    page_key: str,
    show_pause: bool = False,
    paused: bool = False,
) -> None:
    """Render the title, truthful state pill, clock and page controls."""
    pill = state
    if paused and state.state not in {LiveState.REPLAY, LiveState.OFFLINE}:
        pill = StateInfo(
            LiveState.PAUSED,
            "Auto-refresh paused; data is not advancing",
            state.age_seconds,
        )
    seen, remaining, absolute = refresh_caption(updated_at, cache_seconds)
    with st.container(border=True):
        st.title(title)
        st.caption(purpose)
        left, right = st.columns([4, 2])
        with left:
            st.caption(f"State: {pill.state.value} · {pill.caption}")
        with right:
            st.markdown(
                '<div class="fw-header-meta">'
                f"{state_pill_html(pill.state.value)}"
                f'<span class="fw-chip fw-numeric" title="{escape(absolute)}">Updated {escape(seen)}</span>'
                f'<span class="fw-chip fw-numeric">{escape(remaining)}</span>'
                f'<span class="fw-chip">{escape(config.DISPLAY_TZ_LABEL)}</span>'
                f"</div>",
                unsafe_allow_html=True,
            )
        controls = st.columns([1, 1] if show_pause else [1])
        with controls[0]:
            if st.button("Refresh now", key=f"{page_key}_refresh"):
                st.cache_data.clear()
                st.rerun()
        if show_pause:
            with controls[1]:
                st.toggle("Pause", value=paused, key=f"{page_key}_pause")


def delta_html(
    current: float | None,
    previous: float | None,
    *,
    good_when: str = "up",
    suffix: str = "",
    window: str = "vs previous 7 d",
) -> str:
    """Return a delta chip judged by whether the change is good or bad."""
    if current is None or previous is None:
        return ""
    if not isfinite(float(current)) or not isfinite(float(previous)):
        return ""
    difference = float(current) - float(previous)
    if abs(difference) < 1e-9:
        arrow, direction = "→", "neutral"
    else:
        arrow = "▲" if difference > 0 else "▼"
        is_good = difference > 0 if good_when == "up" else difference < 0
        direction = "good" if is_good else "bad"
    magnitude = f"{abs(difference):.1f}{suffix}"
    return (
        f'<span class="fw-delta fw-delta-{direction}">{arrow} '
        f'{escape(magnitude)} <span class="fw-caption">{escape(window)}</span></span>'
    )


def kpi_card_html(
    label: str,
    value: str,
    *,
    status: str = "unknown",
    delta: str = "",
    help_text: str = "",
    changed: bool = False,
    stale: bool = False,
) -> str:
    key = normalize_status(status)
    color = _token(key)
    display = (
        f'<span class="fw-chip">{escape(value)}</span>'
        if len(value) > 14
        else f'<span class="fw-numeric">{escape(value)}</span>'
    )
    changed_class = " fw-kpi-changed" if changed else ""
    stale_badge = '<span class="fw-chip fw-stale-badge">stale</span>' if stale else ""
    tooltip = f' title="{escape(help_text)}"' if help_text else ""
    return (
        f'<div class="fw-kpi{changed_class}" style="--fw-accent:{color}">'
        f'<div class="fw-card-label"{tooltip}>{escape(label)}</div>'
        f'<div class="fw-kpi-value">{display}</div>'
        f"<div>{delta}{stale_badge}</div></div>"
    )


def kpi_card(
    label: str,
    value: str,
    *,
    status: str = "unknown",
    delta: str = "",
    help_text: str = "",
    changed: bool = False,
    stale: bool = False,
    spark: list[float] | None = None,
    key: str | None = None,
) -> None:
    if key:
        state_key = f"_fw_kpi_{key}"
        changed = change_flag(
            st.session_state.get(state_key), value, enabled=not config.demo_enabled()
        )
        st.session_state[state_key] = value
    st.markdown(
        kpi_card_html(
            label,
            value,
            status=status,
            delta=delta,
            help_text=help_text,
            changed=changed,
            stale=stale,
        ),
        unsafe_allow_html=True,
    )
    if spark:
        sparkline(spark, color=normalize_status(status), key=key or label)


@contextmanager
def section_card(title: str, *, subtitle: str = "", info: str = "") -> Iterator[None]:
    with st.container(border=True):
        st.markdown(
            f'<div class="fw-section-title">{escape(title)}</div>',
            unsafe_allow_html=True,
        )
        if subtitle:
            st.caption(escape(subtitle))
        if info:
            st.markdown(
                f'<span class="fw-chip" title="{escape(info)}">ⓘ how to read</span>',
                unsafe_allow_html=True,
            )
        yield


def empty_html(message: str) -> str:
    return f'<div class="fw-empty"><span>○ {escape(message)}</span></div>'


def error_html(message: str, *, reason: str | None = None) -> str:
    code = f'<span class="fw-reason">{escape(reason)}</span>' if reason else ""
    return f'<div class="fw-error"><span>▢ {escape(message)}</span>{code}</div>'


def empty_state(message: str) -> None:
    st.markdown(empty_html(message), unsafe_allow_html=True)


def error_state(message: str, *, reason: str | None = None) -> None:
    st.markdown(error_html(message, reason=reason), unsafe_allow_html=True)


def skeleton() -> None:
    st.markdown('<div class="fw-skeleton"></div>', unsafe_allow_html=True)


def activity_feed_html(rows: list[dict[str, str]], *, limit: int = 10) -> str:
    items = rows[:limit]
    if not items:
        return empty_html("No recent activity")
    lines = []
    for row in items:
        key = normalize_status(row.get("status", "unknown"))
        color = _token(key)
        lines.append(
            f'<div class="fw-activity-row">'
            f'<span class="fw-dot" style="--fw-dot-color:{color}"></span>'
            f'<span class="fw-caption fw-numeric">{escape(row.get("time", "-"))}</span>'
            f"<span>{escape(row.get('message', ''))}</span></div>"
        )
    return "".join(lines)


def activity_feed(rows: list[dict[str, str]], *, limit: int = 10) -> None:
    st.markdown(activity_feed_html(rows, limit=limit), unsafe_allow_html=True)
