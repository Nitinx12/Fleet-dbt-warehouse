"""Dashboard design tokens and Plotly template registration."""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

TOKENS = {
    "ok": "#3BA55D",
    "warn": "#E8A317",
    "fail": "#D64545",
    "unknown": "#8A94A6",
    "info": "#3B82F6",
    "bronze": "#B87333",
    "silver": "#9AA5B1",
    "gold": "#D4AF37",
    "control": "#14A39A",
    "audit": "#5C6BC0",
    "realtime": "#7C5CFA",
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

STATUS_LABELS = {
    "ok": "✔ OK",
    "warn": "▲ WARN",
    "fail": "✖ FAIL",
    "unknown": "– N/A",
    "stale": "▲ STALE",
    "running": "● RUNNING",
}

TEMPLATE_NAME = "fleet"


def _is_dark() -> bool:
    try:
        return st.get_option("theme.base") == "dark"
    except (RuntimeError, KeyError, TypeError):
        return False


def register_template() -> None:
    """Register and set the shared Plotly template."""
    dark = _is_dark()
    font_color = "#E6EDF3" if dark else "#1F2933"
    grid_color = "#2D3748" if dark else "#E5E7EB"
    template = go.layout.Template(
        layout=go.Layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font={"color": font_color, "size": 13},
            title={"x": 0, "xanchor": "left", "font": {"size": 15}},
            legend={
                "orientation": "h",
                "yanchor": "bottom",
                "y": 1.02,
                "x": 0,
                "xanchor": "left",
            },
            margin={"l": 48, "r": 24, "t": 56, "b": 48},
            colorway=OKABE_ITO,
            xaxis={"gridcolor": grid_color, "zerolinecolor": grid_color},
            yaxis={"gridcolor": grid_color, "zerolinecolor": grid_color},
            height=320,
        )
    )
    pio.templates[TEMPLATE_NAME] = template
    pio.templates.default = TEMPLATE_NAME
