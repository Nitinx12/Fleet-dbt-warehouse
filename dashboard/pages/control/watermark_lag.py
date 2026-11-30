"""Watermark lag per active incremental source table."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import config
from dashboard.helpers import charts, layout
from dashboard.helpers.clock import now
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import duration_seconds
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import token

VIEW = "control.v_watermark_lag"
STATUS_COLOR = {
    "OK": token("ok"),
    "WARN": token("warn"),
    "FAIL": token("fail"),
    "UNKNOWN": token("unknown"),
}


def render(frame: pd.DataFrame) -> None:
    layout.page_header(
        "Watermark lag", "Freshness lag by source from control.v_watermark_lag."
    )
    state = sidebar_filters(frame, page_key="control_wm_lag")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No watermark rows in selected filters.")
        return

    f = filtered.copy()
    f["lag_seconds"] = (
        (
            pd.Timestamp(now())
            - pd.to_datetime(f["watermark_updated_at"], utc=True, errors="coerce")
        )
        .dt.total_seconds()
        .clip(lower=0)
    )
    f["label"] = f["source_system"].astype(str) + "." + f["target_table"].astype(str)
    f["status"] = f["status"].astype(str).str.upper()

    warn_fail = int(f["status"].isin(["WARN", "FAIL"]).sum())
    worst = f["lag_seconds"].max()
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        card("Sources", str(len(f)), status="info")
    with c2:
        card("Warn/Fail", str(warn_fail), status="fail" if warn_fail else "ok")
    with c3:
        card(
            "Worst Lag",
            duration_seconds(worst),
            status="fail" if warn_fail else "ok",
        )
    with c4:
        card("Healthy", str(int(f["status"].eq("OK").sum())), status="ok")

    left, right = st.columns([1.4, 1])
    with left:
        plot = f.sort_values("lag_seconds", ascending=True)
        fig = go.Figure()
        fig.add_bar(
            y=plot["label"],
            x=plot["lag_seconds"] / 3600,
            orientation="h",
            marker={
                "color": [
                    STATUS_COLOR.get(s, token("unknown")) for s in plot["status"]
                ],
                "cornerradius": 3,
            },
            hovertemplate="%{y}<br>Lag: %{x:.2f}h<extra></extra>",
        )
        charts.add_band(
            fig,
            axis="x",
            start=config.WATERMARK_LAG_WARN_SECONDS / 3600,
            end=config.WATERMARK_LAG_FAIL_SECONDS / 3600,
            color=token("warn"),
            label="warn",
        )
        charts.add_reference_line(
            fig,
            axis="x",
            value=config.WATERMARK_LAG_FAIL_SECONDS / 3600,
            label="fail",
            color=token("fail"),
        )
        fig.update_layout(xaxis_title="lag (hours)", yaxis_title="")
        fig.update_yaxes(autorange="reversed")
        charts.render(charts._base(fig, title="Watermark Lag by Source"))
    with right:
        mix = f["status"].value_counts().reset_index()
        mix.columns = ["status", "count"]
        charts.status_bars(
            mix,
            names="status",
            values="count",
            title="Lag Status Mix",
            color_map=STATUS_COLOR,
        )

    st.dataframe(
        f.sort_values("lag_seconds", ascending=False)[
            [
                "pipeline_name",
                "source_system",
                "target_table",
                "watermark_value",
                "watermark_updated_at",
                "lag_seconds",
                "status",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
    layout.how_to_read(
        VIEW,
        f"Lag is now-watermark_updated_at. Warn>={config.WATERMARK_LAG_WARN_SECONDS}s, Fail>={config.WATERMARK_LAG_FAIL_SECONDS}s.",
    )
