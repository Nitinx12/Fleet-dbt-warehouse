"""Reusable dashboard components; every data-derived HTML value is escaped."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

import streamlit as st

from dashboard import config
from dashboard.components.kpi import (
    delta_html as _delta_html,
)
from dashboard.components.kpi import (
    escape,
)
from dashboard.components.kpi import (
    kpi_card as _render_kpi_card,
)
from dashboard.components.kpi import (
    kpi_card_html as _kpi_card_markup,
)
from dashboard.domain.live import LiveState, StateInfo
from dashboard.domain.status import normalize_status
from dashboard.helpers.format import format_age, format_ist, now_ist
from dashboard.helpers.theme import STATUS_LABELS, token_set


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
    newest_at: datetime | None = None,
    threshold_seconds: float | None = None,
) -> None:
    """Render the title, truthful state, data-as-of pills and page controls."""
    pill = state
    if paused and state.state not in {LiveState.REPLAY, LiveState.OFFLINE}:
        pill = StateInfo(
            LiveState.PAUSED,
            "Auto-refresh paused; data is not advancing",
            state.age_seconds,
        )
    _, next_refresh, absolute = refresh_caption(updated_at, cache_seconds)
    with st.container(border=True):
        st.title(title)
        st.markdown(
            f'<div class="fw-purpose">{escape(purpose)}</div>', unsafe_allow_html=True
        )
        if pill.state is LiveState.STALE and pill.age_seconds is not None:
            st.html(stale_banner(pill.age_seconds, threshold_seconds))
        left, right = st.columns([4, 1])
        with left:
            st.markdown(
                header_meta_html(
                    pill,
                    next_refresh=next_refresh,
                    absolute=absolute,
                    newest_at=newest_at,
                ),
                unsafe_allow_html=True,
            )
        with right:
            controls = st.columns([1, 1] if show_pause else [1])
            with controls[0]:
                if st.button(
                    "Refresh now",
                    key=f"{page_key}_refresh",
                    type="secondary",
                    icon=":material/refresh:",
                    help="Clear the cached reads and reload this page",
                ):
                    st.cache_data.clear()
                    st.rerun()
            if show_pause:
                with controls[1]:
                    st.toggle("Pause", value=paused, key=f"{page_key}_pause")


def stale_banner(age_seconds: float, threshold_seconds: float | None) -> str:
    """Amber alert strip with the real age and the freshness threshold."""
    threshold_hours = (
        f"{threshold_seconds / 3600:g} h" if threshold_seconds else "unavailable"
    )
    return (
        '<div class="fw-alert fw-alert-warn" role="status">'
        '<span class="fw-alert-glyph" aria-hidden="true">▲</span>'
        f"<span>Data is stale: newest batch finished {escape(format_age(age_seconds))} "
        f"(threshold: {escape(threshold_hours)})</span></div>"
    )


def header_meta_html(
    state: StateInfo,
    *,
    next_refresh: str,
    absolute: str,
    newest_at: datetime | None = None,
) -> str:
    """One right-aligned row: state, data-as-of, page refresh, next refresh, tz."""
    chips = [state_pill_html(state.state.value)]
    if newest_at is not None:
        chips.append(
            f'<span class="fw-chip fw-numeric" title="Newest batch in view">'
            f"Data as of {escape(format_ist(newest_at))}</span>"
        )
    chips.append(
        f'<span class="fw-chip fw-numeric" title="Last read {escape(absolute)}">'
        "Page refreshed just now</span>"
    )
    chips.append(f'<span class="fw-chip fw-numeric">{escape(next_refresh)}</span>')
    chips.append(f'<span class="fw-chip">{escape(config.DISPLAY_TZ_LABEL)}</span>')
    return f'<div class="fw-header-meta">{"".join(chips)}</div>'


def delta_html(
    current: float | None,
    previous: float | None,
    *,
    good_when: str = "up",
    suffix: str = "",
    window: str = "vs previous 7 d",
) -> str:
    """Return a delta chip judged by whether the change is good or bad."""
    return _delta_html(
        current, previous, good_when=good_when, suffix=suffix, window=window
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
    **kwargs: object,
) -> str:
    """Backward-compatible wrapper around the shared KPI card markup."""
    return _kpi_card_markup(
        label,
        value,
        status=status,
        delta=delta,
        tooltip=help_text,
        changed=changed,
        stale=stale,
        **kwargs,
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
    **kwargs: object,
) -> None:
    """Render one KPI card; ``spark`` becomes the in-card trend line."""
    if key:
        state_key = f"_fw_kpi_{key}"
        changed = change_flag(
            st.session_state.get(state_key), value, enabled=not config.demo_enabled()
        )
        st.session_state[state_key] = value
    _render_kpi_card(
        label,
        value,
        status=status,
        delta=delta,
        tooltip=help_text,
        changed=changed,
        stale=stale,
        trend=spark,
        **kwargs,
    )


def section_head_html(title: str, *, subtitle: str = "", info: str = "") -> str:
    """Card header row: title and subtitle left, 'how to read' hint right."""
    sub = f'<div class="fw-section-sub">{escape(subtitle)}</div>' if subtitle else ""
    hint = (
        f'<span class="fw-chip fw-hint" role="img" '
        f'aria-label="How to read: {escape(info)}" title="{escape(info)}">'
        "ⓘ how to read</span>"
        if info
        else ""
    )
    return (
        '<div class="fw-section-head">'
        f'<div class="fw-section-titles">'
        f'<div class="fw-section-title">{escape(title)}</div>{sub}</div>'
        f"{hint}</div>"
    )


@contextmanager
def section_card(title: str, *, subtitle: str = "", info: str = "") -> Iterator[None]:
    with st.container(border=True):
        st.html(section_head_html(title, subtitle=subtitle, info=info))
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
