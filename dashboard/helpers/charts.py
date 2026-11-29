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
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
    )
    return fig


def render(fig: go.Figure, key: str | None = None, *, static: bool = False) -> None:
    config = {"displayModeBar": False, "responsive": True, "staticPlot": static}
    st.plotly_chart(fig, width="stretch", key=key, config=config)


def sparkline(values: list[float], *, color: str = "info", key: str | None = None) -> None:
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


def donut(
    frame: pd.DataFrame,
    *,
    names: str,
    values: str,
    title: str,
    height: int = PRIMARY_HEIGHT,
    color_map: dict[str, str] | None = None,
    hole: float = 0.58,
) -> None:
    fig = px.pie(frame, names=names, values=values, hole=hole, title=title, color=names, color_discrete_map=color_map)
    fig.update_traces(textposition="inside", textinfo="percent+label", hovertemplate="%{label}<br>Count: %{value:,}<br>Share: %{percent}<extra></extra>")
    render(_base(fig, title=title, height=height))


def heatmap(
    matrix: pd.DataFrame,
    *,
    title: str,
    height: int = PRIMARY_HEIGHT,
    color_scale: list[list[float | str]] | None = None,
    zmin: float = 0,
    zmax: float = 1,
) -> None:
    scale = color_scale or [[0, TOKENS["fail"]], [0.5, TOKENS["warn"]], [1, TOKENS["ok"]]]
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


def treemap(
    frame: pd.DataFrame,
    *,
    path: list[str],
    values: str,
    color: str | None = None,
    title: str,
    height: int = PRIMARY_HEIGHT,
    color_discrete_map: dict[str, str] | None = None,
) -> None:
    fig = px.treemap(frame, path=path, values=values, color=color, title=title, color_discrete_map=color_discrete_map)
    fig.update_traces(hovertemplate="<b>%{label}</b><br>Value: %{value:,}<extra></extra>")
    render(_base(fig, title=title, height=height))


def gauge(value: float, *, title: str, max_value: float = 100, height: int = 260) -> None:
    color = TOKENS["ok"] if value >= 75 else TOKENS["warn"] if value >= 60 else TOKENS["fail"]
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        number={"suffix": "/100"},
        title={"text": title},
        gauge={
            "axis": {"range": [0, max_value]},
            "bar": {"color": color},
            "steps": [
                {"range": [0, 60], "color": "rgba(214,69,69,0.12)"},
                {"range": [60, 75], "color": "rgba(232,163,23,0.12)"},
                {"range": [75, 100], "color": "rgba(59,165,93,0.12)"},
            ],
            "threshold": {"line": {"color": TOKENS["info"], "width": 3}, "thickness": 0.8, "value": value},
        },
    ))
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
    if hovertemplate:
        fig.update_traces(hovertemplate=hovertemplate)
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
    if hovertemplate:
        fig.update_traces(hovertemplate=hovertemplate)
    render(_base(fig, title=title, height=height))


def add_reference_line(
    fig: go.Figure, *, axis: str, value: float, label: str, color: str = TOKENS["warn"]
) -> None:
    kwargs = {
        "line_dash": "dash",
        "line_color": color,
        "annotation_text": label,
        "annotation_position": "top left",
    }
    if axis == "x":
        fig.add_vline(x=value, **kwargs)
    else:
        fig.add_hline(y=value, **kwargs)
