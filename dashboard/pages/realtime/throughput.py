"""Realtime throughput from stream health history."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import config
from dashboard.helpers import charts, layout
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.theme import TOKENS

VIEW = "audit.v_stream_health_history"


def render(frame: pd.DataFrame) -> None:
    layout.page_header(
        "Throughput", "Rows per micro-batch from audit.v_stream_health_history."
    )
    if config.demo_enabled():
        st.caption("Replay of recorded events, not live.")
    state = sidebar_filters(frame, page_key="rt_throughput")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty(
            "No stream throughput history in selected range. In live mode this can mean the speed layer is not running."
        )
        layout.how_to_read(
            VIEW,
            "Uses rows_raw per observed health record as micro-batch throughput proxy.",
        )
        return

    plot = filtered.copy()
    plot["observed_at"] = pd.to_datetime(plot["observed_at"], utc=True, errors="coerce")
    plot["rows_raw"] = pd.to_numeric(plot["rows_raw"], errors="coerce")
    plot = plot.sort_values("observed_at")
    if len(plot) > 5000:
        plot = plot.iloc[:: max(1, len(plot) // 5000), :]
    plot["rolling"] = plot["rows_raw"].rolling(3, min_periods=1).mean()
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=plot["observed_at"],
            y=plot["rows_raw"],
            name="rows_raw",
            mode="lines",
            line={"color": TOKENS["info"]},
            hovertemplate="%{x}<br>Rows: %{y}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=plot["observed_at"],
            y=plot["rolling"],
            name="rolling avg",
            mode="lines",
            line={"color": TOKENS["warn"]},
            hovertemplate="%{x}<br>Rolling avg: %{y:.1f}<extra></extra>",
        )
    )
    fig.update_layout(
        xaxis_title="observed at (UTC)", yaxis_title="rows per micro-batch"
    )
    charts.render(charts._base(fig, title="Stream throughput"))
    st.dataframe(
        filtered.sort_values("observed_at", ascending=False),
        use_container_width=True,
        hide_index=True,
    )
    layout.how_to_read(
        VIEW,
        "Line shows rows_raw by observed_at; rolling average smooths spikes. Downsamples above 5000 points.",
    )
