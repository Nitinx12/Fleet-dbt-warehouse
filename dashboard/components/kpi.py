"""KPI dashboard cards: one responsive grid, status accents and inline trends.

Cards are plain HTML rendered through ``st.html``; the browser sanitiser drops
inline ``<svg>`` so the sparkline travels as a data-URI ``<img>`` instead.
"""

from __future__ import annotations

import html
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from math import isfinite
from urllib.parse import quote

import streamlit as st

from dashboard import config
from dashboard.domain.status import normalize_status
from dashboard.helpers.theme import STATUS_GLYPHS, status_word, token_set

__all__ = [
    "delta_html",
    "escape",
    "kpi_card",
    "kpi_card_html",
    "kpi_grid",
    "kpi_grid_html",
    "sparkline_data_uri",
]

# Values longer than this become a chip so a card never overflows.
_PILL_LENGTH = 14
_EMPTY_TEXT = {"", "-", "–", "n/a", "na", "none", "nan"}
# Live/batch states reuse the palette tokens so every accent exists.
_ACCENT_KEYS = {
    "running": "info",
    "stale": "warn",
    "live": "ok",
    "offline": "fail",
    "paused": "warn",
    "replay": "realtime",
}

_depth = 0
_buffer: list[str] = []


def escape(value: object) -> str:
    return html.escape(str(value), quote=True)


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
        f"{escape(magnitude)} "
        f'<span class="fw-caption">{escape(window)}</span></span>'
    )


def sparkline_data_uri(
    values: Sequence[object],
    *,
    color: str,
    width: int = 104,
    height: int = 30,
) -> str | None:
    """Build a tiny SVG line trend; ``None`` when there is nothing to draw."""
    usable: list[float] = []
    for value in values:
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if isfinite(number):
            usable.append(number)
    if len(usable) < 2:
        return None
    low, high = min(usable), max(usable)
    span = (high - low) or 1.0
    pad = 3.0
    step = (width - pad * 2) / (len(usable) - 1)
    points = [
        (
            pad + index * step,
            height - pad - ((value - low) / span) * (height - pad * 2),
        )
        for index, value in enumerate(usable)
    ]
    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    last_x, last_y = points[-1]
    stroke = escape(color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" aria-hidden="true">'
        f'<polyline points="{polyline}" fill="none" stroke="{stroke}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="2.5" fill="{stroke}"/>'
        f"</svg>"
    )
    return "data:image/svg+xml," + quote(svg, safe="")


def _value_html(value: object, *, pill: bool, status: str) -> str:
    if value is None:
        text = ""
    else:
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = None
        text = str(value)
        if number is not None and not isfinite(number):
            text = ""
    if text.strip().lower() in _EMPTY_TEXT:
        return '<span class="fw-kpi-value fw-kpi-empty">-</span>'
    if pill:
        return (
            f'<span class="fw-kpi-pill fw-kpi-pill--{status}">'
            f"{escape(text.upper())}</span>"
        )
    if len(text) > _PILL_LENGTH:
        return (
            f'<span class="fw-kpi-value fw-kpi-value--text">'
            f'<span class="fw-chip">{escape(text)}</span></span>'
        )
    return f'<span class="fw-kpi-value">{escape(text)}</span>'


def _progress_html(value: float, status: str) -> str:
    bounded = max(0.0, min(100.0, float(value)))
    return (
        f'<div class="fw-kpi-progress" role="progressbar" aria-valuenow="{bounded:.0f}" '
        f'aria-valuemin="0" aria-valuemax="100">'
        f'<div class="fw-kpi-progress-bar fw-kpi-progress-bar--{status}" '
        f'style="width:{bounded:.1f}%"></div></div>'
    )


def kpi_card_html(
    label: str,
    value: object,
    status: str = "unknown",
    sub: str | None = None,
    delta: str | None = None,
    trend: Sequence[object] | None = None,
    tooltip: str | None = None,
    icon: str | None = None,
    *,
    unit: str | None = None,
    pill: bool = False,
    progress: float | None = None,
    progress_status: str | None = None,
    breakdown: str | None = None,
    changed: bool = False,
    stale: bool = False,
) -> str:
    """Return the HTML for a single KPI card."""
    key = normalize_status(status)
    tokens = token_set()
    accent_key = _ACCENT_KEYS.get(key, key)
    accent = tokens.get(accent_key, tokens["unknown"])
    classes = ["fw-kpi", f"fw-kpi--{accent_key}"]
    if changed:
        classes.append("fw-kpi-changed")
    if stale:
        classes.append("fw-kpi-stale")

    icon_html = (
        f'<span class="fw-kpi-ico" aria-hidden="true">{escape(icon)}</span>'
        if icon
        else ""
    )
    word = status_word(key)
    flag = (
        f'<span class="fw-kpi-flag fw-kpi-flag--{accent_key}" role="img" '
        f'aria-label="Status {escape(word)}" title="Status {escape(word)}">'
        f"{STATUS_GLYPHS.get(key, '–')}</span>"
    )
    help_html = (
        f'<span class="fw-kpi-help" role="img" aria-label="About this metric" '
        f'title="{escape(tooltip)}">?</span>'
        if tooltip
        else ""
    )
    unit_html = f'<span class="fw-kpi-unit">{escape(unit)}</span>' if unit else ""
    parts = [
        f'<div class="{" ".join(classes)}" style="--fw-accent:{accent}">',
        '<div class="fw-kpi-head">',
        (
            f'<span class="fw-kpi-head-start">{icon_html}'
            f'<span class="fw-kpi-label">{escape(label)}</span>{flag}</span>'
        ),
        help_html,
        "</div>",
        (
            f'<div class="fw-kpi-value-row">'
            f"{_value_html(value, pill=pill, status=accent_key)}{unit_html}</div>"
        ),
    ]
    if progress is not None:
        parts.append(_progress_html(progress, progress_status or accent_key))
    if sub:
        parts.append(f'<div class="fw-kpi-sub">{escape(sub)}</div>')
    delta_html_markup = delta or ""
    stale_badge = '<span class="fw-chip fw-stale-badge">stale</span>' if stale else ""
    if delta_html_markup or stale_badge:
        parts.append(f'<div class="fw-kpi-meta">{delta_html_markup}{stale_badge}</div>')
    spark = sparkline_data_uri(trend or [], color=accent) if trend else None
    if spark:
        parts.append(
            f'<img class="fw-kpi-trend" src="{spark}" alt="" aria-hidden="true">'
        )
    if breakdown:
        body = escape(breakdown).replace("\n", "<br>")
        parts.append(
            '<details class="fw-kpi-breakdown"><summary>Breakdown</summary>'
            f"<div>{body}</div></details>"
        )
    parts.append("</div>")
    return "".join(parts)


def kpi_grid_html(cards: Sequence[str]) -> str:
    """Wrap card markup in the responsive dashboard grid."""
    return f'<div class="fw-kpi-grid">{"".join(cards)}</div>'


@contextmanager
def kpi_grid() -> Iterator[None]:
    """Collect every ``kpi_card`` inside the block into one CSS grid."""
    global _depth, _buffer
    _depth += 1
    outer = _buffer
    _buffer = []
    try:
        yield
    finally:
        cards, _buffer = _buffer, outer
        _depth -= 1
        if _depth == 0:
            st.html(kpi_grid_html(cards))


def kpi_card(
    label: str,
    value: object,
    status: str = "unknown",
    sub: str | None = None,
    delta: str | None = None,
    trend: Sequence[object] | None = None,
    tooltip: str | None = None,
    icon: str | None = None,
    **kwargs: object,
) -> None:
    """Render one KPI card; inside ``kpi_grid()`` it joins the grid instead."""
    key = kwargs.pop("key", None)
    if key is not None:
        state_key = f"_fw_kpi_{key}"
        previous = st.session_state.get(state_key)
        if not config.demo_enabled() and previous is not None and previous != value:
            kwargs["changed"] = True
        st.session_state[state_key] = value
    markup = kpi_card_html(
        label, value, status, sub, delta, trend, tooltip, icon, **kwargs
    )
    if _depth:
        _buffer.append(markup)
    else:
        st.html(markup)
