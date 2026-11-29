"""Realtime event quality from stream health history."""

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
    paused = bool(st.session_state.get("rt_quality_pause", False))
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
        "Event quality",
        "Accepted/rejected/late/dlq proxy from audit.v_stream_health_history.",
        page_key="rt_quality",
        show_pause=True,
        paused=paused,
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
    plot["observed_at"] = pd.to_datetime(
        plot["observed_at"], utc=True, errors="coerce"
    ).dt.tz_convert(config.DISPLAY_TZ)
    for col in ["rows_raw", "rejected", "late_dropped"]:
        plot[col] = pd.to_numeric(plot[col], errors="coerce").fillna(0)
    plot["accepted"] = (
        plot["rows_raw"] - plot["rejected"] - plot["late_dropped"]
    ).clip(lower=0)
    plot["dead_lettered"] = 0
    plot = plot.dropna(subset=["observed_at"]).sort_values("observed_at")
    if not charts.enough_history(plot):
        layout.empty("Need at least 3 observations for an event-quality trend.")
    else:
        fig = go.Figure()
        for name, col, color in [
            ("accepted", "accepted", token("ok")),
            ("late dropped", "late_dropped", token("warn")),
            ("rejected", "rejected", token("fail")),
            ("dead-lettered", "dead_lettered", token("unknown")),
        ]:
            fig.add_bar(
                x=plot["observed_at"],
                y=plot[col],
                name=name,
                marker={"color": color, "cornerradius": 3},
                hovertemplate="%{x}<br>" + name + ": %{y}<extra></extra>",
            )
        fig.update_layout(
            barmode="stack",
            barnorm="percent",
            xaxis_title=f"observed at ({config.DISPLAY_TZ_LABEL})",
            yaxis_title="share (%)",
        )
        charts.render(charts._base(fig, title="Event quality over time"))
    show = plot[
        [
            "observed_at",
            "rows_raw",
            "accepted",
            "late_dropped",
            "rejected",
            "dead_lettered",
        ]
    ].copy()
    show["observed_at"] = show["observed_at"].map(format_ist)
    st.dataframe(show, width="stretch", hide_index=True)
    layout.how_to_read(
        VIEW,
        f"100% stacked bars show quality mix by micro-batch in {config.DISPLAY_TZ_LABEL}. Dead-letter count is shown as 0 unless a view exposes it.",
    )
