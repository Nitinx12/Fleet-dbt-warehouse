"""Realtime event quality from stream health history."""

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
        "Event quality",
        "Accepted/rejected/late/dlq proxy from audit.v_stream_health_history.",
    )
    if config.demo_enabled():
        st.caption("Replay of recorded events, not live.")
    state = sidebar_filters(frame, page_key="rt_quality")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No stream quality history in selected range.")
        layout.how_to_read(
            VIEW,
            "Quality components come from stream health counters; no row payloads are shown.",
        )
        return

    plot = filtered.copy()
    plot["observed_at"] = pd.to_datetime(plot["observed_at"], utc=True, errors="coerce")
    for col in ["rows_raw", "rejected", "late_dropped"]:
        plot[col] = pd.to_numeric(plot[col], errors="coerce").fillna(0)
    plot["accepted"] = (
        plot["rows_raw"] - plot["rejected"] - plot["late_dropped"]
    ).clip(lower=0)
    plot["dead_lettered"] = 0
    plot = plot.sort_values("observed_at")
    fig = go.Figure()
    for name, col, color in [
        ("accepted", "accepted", TOKENS["ok"]),
        ("late dropped", "late_dropped", TOKENS["warn"]),
        ("rejected", "rejected", TOKENS["fail"]),
        ("dead-lettered", "dead_lettered", TOKENS["unknown"]),
    ]:
        fig.add_bar(
            x=plot["observed_at"],
            y=plot[col],
            name=name,
            marker_color=color,
            hovertemplate="%{x}<br>" + name + ": %{y}<extra></extra>",
        )
    fig.update_layout(
        barmode="stack",
        barnorm="percent",
        xaxis_title="observed at (UTC)",
        yaxis_title="share (%)",
    )
    charts.render(charts._base(fig, title="Event quality over time"))
    st.dataframe(
        plot[
            [
                "observed_at",
                "rows_raw",
                "accepted",
                "late_dropped",
                "rejected",
                "dead_lettered",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )
    layout.how_to_read(
        VIEW,
        "100% stacked bars show quality mix by micro-batch. Dead-letter count is shown as 0 unless a view exposes it.",
    )
