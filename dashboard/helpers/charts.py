"""Plotly chart wrappers with shared template and formatting."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.helpers.theme import TOKENS, register_template, rgba, token_set

PRIMARY_HEIGHT = 320
SECONDARY_HEIGHT = 240
SPARKLINE_HEIGHT = 56
HISTORY_STRIP_HEIGHT = 72
MIN_TREND_POINTS = 3


def enough_history(frame: pd.DataFrame, *, column: str | None = None) -> bool:
    """Trend charts need at least MIN_TREND_POINTS usable rows."""
    if column is None:
        return len(frame) >= MIN_TREND_POINTS
    return int(frame[column].notna().sum()) >= MIN_TREND_POINTS


def _base(fig: go.Figure, *, title: str, height: int = PRIMARY_HEIGHT) -> go.Figure:
    register_template()
    fig.update_layout(
        title=title,
        height=height,
        margin={"l": 24, "r": 24, "t": 56, "b": 24},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
        },
    )
    return fig


def render(fig: go.Figure, key: str | None = None, *, static: bool = False) -> None:
    config = {"displayModeBar": False, "responsive": True, "staticPlot": static}
    st.plotly_chart(fig, width="stretch", key=key, config=config)


def sparkline(
    values: list[float], *, color: str = "info", key: str | None = None
) -> None:
    """Render a quiet KPI sparkline with a zero baseline and no hover labels."""
    register_template()
    colors = token_set()
    line = colors.get(_STATE_COLORS.get(color, color), colors["info"])
    fig = go.Figure(
        go.Scatter(
            y=values,
            mode="lines",
            line={"color": line, "width": 2},
            fill="tozeroy",
            fillcolor=rgba(line, 0.1),
            hoverinfo="skip",
        )
    )
    fig.add_hline(y=0, line={"color": colors["border"], "width": 1})
    fig.update_layout(
        height=SPARKLINE_HEIGHT,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        xaxis={"visible": False, "fixedrange": True},
        yaxis={"visible": False, "fixedrange": True},
        hovermode=False,
    )
    render(fig, key=key, static=True)


_STATE_COLORS = {
    "live": "ok",
    "offline": "fail",
    "paused": "warn",
    "stale": "warn",
    "running": "info",
}


def status_bars(
    frame: pd.DataFrame,
    *,
    names: str,
    values: str,
    title: str,
    height: int = SECONDARY_HEIGHT,
    color_map: dict[str, str] | None = None,
) -> None:
    """Show a status mix as a ranked bar chart, never as a part-to-whole circle."""
    ordered = frame.sort_values(values, ascending=True)
    colors = token_set()
    fallback = colors["unknown"]
    fig = go.Figure(
        go.Bar(
            x=ordered[values],
            y=ordered[names].astype(str),
            orientation="h",
            marker={
                "color": [
                    (color_map or {}).get(str(name), fallback)
                    for name in ordered[names]
                ],
                "cornerradius": 3,
            },
            text=ordered[values].map(lambda value: f"{int(value):,}"),
            textposition="outside",
            hovertemplate="%{y}<br>Count: %{x:,}<extra></extra>",
        )
    )
    fig.update_layout(xaxis_title="count", yaxis_title="", bargap=0.3)
    fig.update_yaxes(autorange="reversed")
    render(_base(fig, title=title, height=height))


def emphasize_last(
    fig: go.Figure,
    *,
    x: object,
    y: float,
    label: str = "latest",
    color: str = "info",
) -> None:
    """Mark the most recent point without adding a tool-bar or fake motion."""
    colors = token_set()
    fig.add_trace(
        go.Scatter(
            x=[x],
            y=[y],
            mode="markers+text",
            text=[label],
            textposition="top center",
            marker={"color": colors.get(color, colors["info"]), "size": 8},
            showlegend=False,
            hoverinfo="skip",
        )
    )


def heatmap(
    matrix: pd.DataFrame,
    *,
    title: str,
    height: int = PRIMARY_HEIGHT,
    color_scale: list[list[float | str]] | None = None,
    zmin: float = 0,
    zmax: float = 1,
) -> None:
    scale = color_scale or [
        [0, TOKENS["fail"]],
        [0.5, TOKENS["warn"]],
        [1, TOKENS["ok"]],
    ]
    fig = go.Figure(
        data=go.Heatmap(
            z=matrix.values,
            x=[str(c) for c in matrix.columns],
            y=[str(i) for i in matrix.index],
            colorscale=scale,
            zmin=zmin,
            zmax=zmax,
            hovertemplate="Row: %{y}<br>Col: %{x}<br>Value: %{z}<extra></extra>",
            xgap=2,
            ygap=2,
        )
    )
    fig.update_layout(xaxis_title="", yaxis_title="")
    render(_base(fig, title=title, height=height))


def bar(
    frame: pd.DataFrame,
    *,
    x: str,
    y: str,
    title: str,
    color: str | None = None,
    orientation: str = "h",
    height: int = PRIMARY_HEIGHT,
    hovertemplate: str | None = None,
    color_discrete_map: dict[str, str] | None = None,
) -> None:
    fig = px.bar(
        frame,
        x=x,
        y=y,
        title=title,
        color=color,
        orientation=orientation,
        color_discrete_map=color_discrete_map,
    )
    fig.update_traces(
        marker={"cornerradius": 3},
        hovertemplate=hovertemplate or "%{y}<br>%{x}<extra></extra>",
    )
    render(_base(fig, title=title, height=height))


def line(
    frame: pd.DataFrame,
    *,
    x: str,
    y: str,
    title: str,
    color: str | None = None,
    markers: bool = True,
    height: int = PRIMARY_HEIGHT,
    hovertemplate: str | None = None,
    color_discrete_map: dict[str, str] | None = None,
) -> None:
    fig = px.line(
        frame,
        x=x,
        y=y,
        title=title,
        color=color,
        markers=markers,
        color_discrete_map=color_discrete_map,
    )
    fig.update_traces(
        mode="lines+markers" if markers else "lines",
        line={"width": 2},
        marker={"size": 6},
        hovertemplate=hovertemplate or "%{y}<br>%{x}<extra></extra>",
    )
    render(_base(fig, title=title, height=height))


def add_reference_line(
    fig: go.Figure, *, axis: str, value: float, label: str, color: str | None = None
) -> None:
    kwargs = {
        "line_dash": "dash",
        "line_color": color or token_set()["warn"],
        "annotation_text": label,
        "annotation_position": "top left",
    }
    if axis == "x":
        fig.add_vline(x=value, **kwargs)
    else:
        fig.add_hline(y=value, **kwargs)


def add_band(
    fig: go.Figure, *, axis: str, start: float, end: float, color: str, label: str
) -> None:
    kwargs = {
        "fillcolor": rgba(color, 0.1),
        "line_width": 0,
        "annotation_text": label,
        "annotation_position": "top left",
    }
    if axis == "x":
        fig.add_vrect(x0=start, x1=end, **kwargs)
    else:
        fig.add_hrect(y0=start, y1=end, **kwargs)
