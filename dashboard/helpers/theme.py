"""Dashboard design tokens, contrast checks and Plotly template."""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

STATUS = {
    "ok": "#3BA55D",
    "warn": "#E8A317",
    "fail": "#D64545",
    "unknown": "#8A94A6",
    "info": "#3B82F6",
}
STATUS_LIGHT = {
    "ok": "#1E7E45",
    "warn": "#9A6400",
    "fail": "#B32D2D",
    "unknown": "#5F6D80",
    "info": "#2563EB",
}
LAYERS = {
    "bronze": "#B87333",
    "silver": "#9AA5B1",
    "gold": "#D4AF37",
    "control": "#14A39A",
    "audit": "#5C6BC0",
    "realtime": "#7C5CFA",
}
SURFACES = {
    "dark": {
        "bg": "#0B0F14",
        "surface": "#121820",
        "surface_raised": "#1A222D",
        "border": "#263140",
        "text": "#E6EAF0",
        "text_secondary": "#9AA7B8",
        "text_muted": "#8492A6",
    },
    "light": {
        "bg": "#F5F7FA",
        "surface": "#FFFFFF",
        "surface_raised": "#F0F3F7",
        "border": "#DDE3EA",
        "text": "#1B2430",
        "text_secondary": "#556275",
        "text_muted": "#5F6D80",
    },
}
OKABE_ITO = [
    "#0072B2",
    "#E69F00",
    "#009E73",
    "#CC79A7",
    "#56B4E9",
    "#D55E00",
    "#999999",
    "#000000",
]
FONT_UI = 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif'
FONT_MONO = 'JetBrains Mono, ui-monospace, "SF Mono", Consolas, monospace'
TYPE_SCALE = {
    "page_title": {"size": 28, "weight": 700, "line_height": 1.15},
    "section_title": {"size": 18, "weight": 600, "line_height": 1.3},
    "card_label": {"size": 12, "weight": 600, "spacing": 0.06},
    "kpi_value": {"size": 32, "weight": 600, "line_height": 1.1},
    "body": {"size": 14, "weight": 400, "line_height": 1.5},
    "caption": {"size": 12, "weight": 400, "line_height": 1.4},
    "table": {"size": 13, "weight": 400, "line_height": 1.4},
}
SPACING = {"unit": 8, "card_padding": 16, "gap": 16, "radius": 12, "border": 1}
STATUS_LABELS = {
    "ok": "✔ OK",
    "warn": "▲ WARN",
    "fail": "✖ FAIL",
    "unknown": "– N/A",
    "stale": "▲ STALE",
    "running": "● RUNNING",
    "live": "● LIVE",
    "offline": "– OFFLINE",
    "replay": "● REPLAY",
    "paused": "■ PAUSED",
}
# Colour is never the only signal: every status keeps its glyph and its word.
STATUS_GLYPHS = {
    "ok": "✔",
    "warn": "▲",
    "fail": "✖",
    "unknown": "–",
    "stale": "▲",
    "running": "●",
    "live": "●",
    "offline": "–",
    "replay": "●",
    "paused": "■",
    "info": "●",
}
TEMPLATE_NAME = "fleet"


def status_word(key: str) -> str:
    """Plain word for a status, glyph stripped: ``ok`` -> ``OK``."""
    return STATUS_LABELS.get(key, str(key).upper()).split(" ", 1)[-1]


def rgba(color: str, alpha: float) -> str:
    value = color.lstrip("#")
    channels = [int(value[i : i + 2], 16) for i in (0, 2, 4)]
    return f"rgba({channels[0]}, {channels[1]}, {channels[2]}, {alpha})"


def _luminance(color: str) -> float:
    channels = [int(color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground: str, background: str) -> float:
    first, second = sorted(
        (_luminance(foreground), _luminance(background)), reverse=True
    )
    return (first + 0.05) / (second + 0.05)


def status_tints(
    colors: dict[str, str] | None = None, alpha: float = 0.12
) -> dict[str, str]:
    palette = colors or STATUS
    return {f"{name}_bg": rgba(color, alpha) for name, color in palette.items()}


def token_set(mode: str | None = None) -> dict[str, str]:
    """Return every semantic token for one theme."""
    selected = mode or ("dark" if _is_dark() else "light")
    tokens = dict(SURFACES[selected])
    palette = STATUS_LIGHT if selected == "light" else STATUS
    tokens.update(palette)
    tokens.update(LAYERS)
    tokens.update(status_tints(palette))
    tokens["replay"] = LAYERS["realtime"]
    tokens["replay_bg"] = rgba(LAYERS["realtime"], 0.12)
    tokens["transparent"] = "rgba(0, 0, 0, 0)"
    return tokens


TOKENS = token_set("dark")


def token(name: str, mode: str | None = None) -> str:
    return token_set(mode)[name]


def _is_dark() -> bool:
    try:
        return st.get_option("theme.base") == "dark"
    except (RuntimeError, KeyError, TypeError):
        return False


def register_template() -> None:
    """Register and set the shared Plotly template."""
    dark = _is_dark()
    colors = token_set()
    grid = rgba(colors["border"], 0.35 if dark else 0.55)
    template = go.layout.Template(
        layout=go.Layout(
            paper_bgcolor=colors["transparent"],
            plot_bgcolor=colors["transparent"],
            font={
                "family": FONT_UI,
                "size": TYPE_SCALE["body"]["size"],
                "color": colors["text_secondary"],
            },
            title=None,
            legend={
                "orientation": "h",
                "yanchor": "bottom",
                "y": 1.02,
                "x": 0,
                "xanchor": "left",
                "font": {"size": TYPE_SCALE["caption"]["size"]},
            },
            margin={"l": 16, "r": 16, "t": 24, "b": 24},
            colorway=OKABE_ITO,
            bargap=0.25,
            hovermode="x unified",
            hoverlabel={
                "bgcolor": colors["surface_raised"],
                "bordercolor": colors["border"],
                "font": {
                    "family": FONT_UI,
                    "size": TYPE_SCALE["caption"]["size"],
                    "color": colors["text"],
                },
            },
            xaxis={
                "showgrid": False,
                "zeroline": False,
                "showline": False,
                "ticks": "",
                "tickfont": {
                    "size": TYPE_SCALE["caption"]["size"],
                    "color": colors["text_muted"],
                },
            },
            yaxis={
                "showgrid": True,
                "gridcolor": grid,
                "zeroline": False,
                "showline": False,
                "ticks": "",
                "tickfont": {
                    "size": TYPE_SCALE["caption"]["size"],
                    "color": colors["text_muted"],
                },
            },
            height=320,
        )
    )
    pio.templates[TEMPLATE_NAME] = template
    pio.templates.default = TEMPLATE_NAME
