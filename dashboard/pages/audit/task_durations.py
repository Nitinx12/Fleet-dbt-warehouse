"""Task duration Gantt and slowest tasks."""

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
from dashboard.helpers.format import duration_seconds
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import token

VIEW = "audit.v_task_durations"
STATUS_COLOR = {
    "SUCCEEDED": token("ok"),
    "FAILED": token("fail"),
    "RUNNING": token("info"),
    "SKIPPED": token("unknown"),
    "UP_FOR_RETRY": token("warn"),
}


def render(frame: pd.DataFrame) -> None:
    layout.page_header("Task durations", "Task timing from audit.v_task_durations.")
    state = sidebar_filters(frame, page_key="audit_tasks")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No task runs in selected filters.")
        return

    f = filtered.copy()
    f["duration_seconds"] = pd.to_numeric(f["duration_seconds"], errors="coerce")
    f["started_at"] = pd.to_datetime(
        f["started_at"], utc=True, errors="coerce"
    ).dt.tz_convert(config.DISPLAY_TZ)
    f["ended_at"] = pd.to_datetime(
        f["ended_at"], utc=True, errors="coerce"
    ).dt.tz_convert(config.DISPLAY_TZ)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        card("Task Runs", f"{len(f):,}", status="info")
    with c2:
        card(
            "Failed",
            str(int(f["status"].astype(str).str.upper().eq("FAILED").sum())),
            status="fail"
            if f["status"].astype(str).str.upper().eq("FAILED").any()
            else "ok",
        )
    with c3:
        card(
            "Avg Duration",
            duration_seconds(f["duration_seconds"].mean())
            if f["duration_seconds"].notna().any()
            else "-",
            status="info",
        )
    with c4:
        card(
            "Max Duration",
            duration_seconds(f["duration_seconds"].max())
            if f["duration_seconds"].notna().any()
            else "-",
            status="warn",
        )

    batch_ids = (
        f.sort_values("started_at", ascending=False)["batch_id"]
        .astype(str)
        .drop_duplicates()
        .tolist()
    )
    selected = st.selectbox("Batch for Gantt", batch_ids, index=0)
    batch = f[f["batch_id"].astype(str) == selected].dropna(
        subset=["started_at", "ended_at"]
    )
    if not batch.empty:
        fig = px.timeline(
            batch.sort_values("started_at"),
            x_start="started_at",
            x_end="ended_at",
            y="task_id",
            color="status",
            color_discrete_map=STATUS_COLOR,
            hover_data=["duration_seconds", "layer", "try_number"],
        )
        fig.update_yaxes(autorange="reversed")
        fig.update_layout(
            xaxis_title=f"time ({config.DISPLAY_TZ_LABEL})", yaxis_title="task"
        )
        charts.render(charts._base(fig, title=f"Batch {selected} Timeline"))

    left, right = st.columns(2)
    with left:
        slow = (
            f.groupby("task_id", as_index=False)["duration_seconds"]
            .mean()
            .dropna()
            .sort_values("duration_seconds", ascending=False)
            .head(10)
        )
        fig2 = px.bar(
            slow.sort_values("duration_seconds"),
            x="duration_seconds",
            y="task_id",
            orientation="h",
            color_discrete_sequence=[token("audit")],
        )
        fig2.update_traces(
            marker={"cornerradius": 3},
            hovertemplate="%{y}<br>Avg: %{x:.1f}s<extra></extra>",
        )
        fig2.update_layout(xaxis_title="avg seconds", yaxis_title="")
        fig2.update_yaxes(autorange="reversed")
        charts.render(charts._base(fig2, title="Top 10 Slowest Tasks"))
    with right:
        mix = f["status"].astype(str).str.upper().value_counts().reset_index()
        mix.columns = ["status", "count"]
        charts.status_bars(
            mix,
            names="status",
            values="count",
            title="Task Status Mix",
            color_map=STATUS_COLOR,
        )

    st.dataframe(
        f.sort_values("started_at", ascending=False)[
            [
                "batch_id",
                "task_id",
                "layer",
                "status",
                "started_at",
                "ended_at",
                "duration_seconds",
                "try_number",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
    layout.how_to_read(
        VIEW,
        f"Gantt shows selected batch task windows in {config.DISPLAY_TZ_LABEL}. Slowest chart averages duration across filtered runs.",
    )
