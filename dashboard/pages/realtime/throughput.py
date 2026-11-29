"""Realtime throughput from stream health history."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import config
from dashboard.helpers import charts, layout, live
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import format_ist
from dashboard.helpers.theme import token

VIEW = "audit.v_stream_health_history"


def render(frame: pd.DataFrame) -> None:
    paused = bool(st.session_state.get("rt_throughput_pause", False))
    interval = live.refresh_interval(paused=paused)
    if hasattr(st, "fragment"):

        @st.fragment(run_every=interval)
        def _inner() -> None:
            _render(frame, paused=paused)

        _inner()
    else:
        _render(frame, paused=paused)


def _render(frame: pd.DataFrame, *, paused: bool = False) -> None:
    layout.page_header(
        "Throughput",
        "Rows per micro-batch from audit.v_stream_health_history.",
        page_key="rt_throughput",
        show_pause=True,
        paused=paused,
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

    if not charts.enough_history(filtered):
        layout.empty("Need at least 3 observations for a throughput trend.")
    else:
        plot = filtered.copy()
        plot["observed_at"] = pd.to_datetime(
            plot["observed_at"], utc=True, errors="coerce"
        ).dt.tz_convert(config.DISPLAY_TZ)
        plot["rows_raw"] = pd.to_numeric(plot["rows_raw"], errors="coerce")
        plot = plot.dropna(subset=["observed_at", "rows_raw"]).sort_values(
            "observed_at"
        )
        if len(plot) > 5000:
            plot = plot.iloc[:: max(1, len(plot) // 5000), :]
        plot["rolling"] = plot["rows_raw"].rolling(3, min_periods=3).mean()
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=plot["observed_at"],
                y=plot["rows_raw"],
                name="rows_raw",
                mode="lines",
                line={"color": token("info"), "width": 2},
                hovertemplate="%{x}<br>Rows: %{y}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=plot["observed_at"],
                y=plot["rolling"],
                name="rolling avg",
                mode="lines",
                line={"color": token("warn"), "width": 2},
                hovertemplate="%{x}<br>Rolling avg: %{y:.1f}<extra></extra>",
            )
        )
        charts.emphasize_last(
            fig,
            x=plot["observed_at"].iloc[-1],
            y=float(plot["rows_raw"].iloc[-1]),
            label="latest",
            color="info",
        )
        fig.update_layout(
            xaxis_title=f"observed at ({config.DISPLAY_TZ_LABEL})",
            yaxis_title="rows per micro-batch",
        )
        charts.render(charts._base(fig, title="Stream throughput"))
    show = filtered.sort_values("observed_at", ascending=False).copy()
    show["observed_at"] = show["observed_at"].map(format_ist)
    st.dataframe(show, width="stretch", hide_index=True)
    layout.how_to_read(
        VIEW,
        f"Line shows rows_raw by observed_at in {config.DISPLAY_TZ_LABEL}; the 3-point rolling average smooths spikes. Downsamples above 5000 points.",
    )
