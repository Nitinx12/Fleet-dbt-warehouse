"""Recent watermark history."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard import config
from dashboard.helpers import charts, layout
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import format_ist
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import token

VIEW = "control.v_watermark_history_recent"


def render(frame: pd.DataFrame) -> None:
    layout.page_header(
        "Watermark history",
        "Recent watermark advances/resets from control.v_watermark_history_recent.",
    )
    state = sidebar_filters(frame, page_key="control_wm_hist")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No watermark history in the selected range/filters.")
        layout.how_to_read(
            VIEW,
            "Shows ADVANCE/RESET events. Use for debugging stalled loads and backfills.",
        )
        return

    filtered = filtered.copy()
    filtered["changed_at"] = pd.to_datetime(
        filtered["changed_at"], utc=True, errors="coerce"
    ).dt.tz_convert(config.DISPLAY_TZ)
    filtered["label"] = (
        filtered["source_system"].astype(str)
        + "."
        + filtered["target_table"].astype(str)
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        card("Events", str(len(filtered)), status="info")
    with c2:
        card(
            "Resets",
            str(int(filtered["change_type"].astype(str).str.upper().eq("RESET").sum())),
            status="warn",
        )
    with c3:
        card("Tables", str(filtered["label"].nunique()), status="info")

    tables = sorted(filtered["label"].dropna().unique().tolist())
    selected = st.multiselect("Tables to plot", tables, default=tables[:5])
    plot = (
        filtered[filtered["label"].isin(selected)]
        .dropna(subset=["changed_at"])
        .sort_values("changed_at")
    )
    if not charts.enough_history(plot):
        layout.empty("Need at least 3 watermark changes for a trend.")
    else:
        fig = px.line(
            plot,
            x="changed_at",
            y="label",
            color="change_type",
            markers=True,
            color_discrete_map={"ADVANCE": token("ok"), "RESET": token("warn")},
            hover_data=["old_value", "new_value", "reason", "batch_id"],
        )
        fig.update_traces(
            line={"width": 2},
            marker={"size": 6},
            hovertemplate="Table %{y}<br>%{x}<br>%{fullData.name}<br>old=%{customdata[0]}<br>new=%{customdata[1]}<extra></extra>",
        )
        fig.update_layout(
            xaxis_title=f"changed at ({config.DISPLAY_TZ_LABEL})",
            yaxis_title="source table",
        )
        charts.render(charts._base(fig, title="Watermark changes over time"))

    show = filtered.sort_values("changed_at", ascending=False)[
        [
            "changed_at",
            "pipeline_name",
            "label",
            "change_type",
            "old_value",
            "new_value",
            "batch_id",
            "reason",
            "changed_by",
        ]
    ].copy()
    show["changed_at"] = show["changed_at"].map(format_ist)
    st.dataframe(show, width="stretch", hide_index=True)
    layout.how_to_read(
        VIEW,
        f"Step-like changes represent watermark movement in {config.DISPLAY_TZ_LABEL}. RESET events are highlighted; review reason before backfilling.",
    )
