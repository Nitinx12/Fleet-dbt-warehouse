"""Control > Batch state: the latest run per pipeline."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import config
from dashboard.domain.status import age_seconds, last_run_age
from dashboard.domain.trust_score import trust_score
from dashboard.helpers import charts, layout
from dashboard.helpers.clock import now as dashboard_now
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import duration_seconds
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import token

VIEW = "control.v_batch_current"
STATUS_COLOR = {
    "SUCCEEDED": token("ok"),
    "FAILED": token("fail"),
    "RUNNING": token("info"),
    "CANCELLED": token("warn"),
}


def render(frame: pd.DataFrame) -> None:
    layout.page_header(
        "Batch state", "Latest batch per pipeline from control.v_batch_current."
    )
    state = sidebar_filters(frame, page_key="control_batch")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No batch runs in the selected range/filters.")
        layout.how_to_read(
            VIEW, "Shows latest batch status, freshness SLA, and duration."
        )
        return

    now = pd.Timestamp(dashboard_now())
    rows = []
    for row in filtered.itertuples(index=False):
        ref = (
            pd.to_datetime(row.finished_at, utc=True, errors="coerce")
            if pd.notna(row.finished_at)
            else pd.to_datetime(row.started_at, utc=True, errors="coerce")
        )
        age = age_seconds(
            ref.to_pydatetime() if pd.notna(ref) else None, now=now.to_pydatetime()
        )
        freshness = last_run_age(
            ref.to_pydatetime() if pd.notna(ref) else None,
            now=now.to_pydatetime(),
            stale_after_seconds=config.BATCH_STALE_AFTER_SECONDS,
        )
        score, grade = trust_score(
            str(row.status),
            age_seconds=age,
            stale_after_seconds=config.BATCH_STALE_AFTER_SECONDS,
        )
        rows.append(
            {
                "pipeline_name": row.pipeline_name,
                "status": str(row.status).upper(),
                "freshness": freshness.value.upper(),
                "finished_at": row.finished_at,
                "started_at": row.started_at,
                "duration": duration_seconds(row.duration_seconds),
                "trust": score,
                "grade": grade,
                "error_message": row.error_message,
            }
        )
    summary = pd.DataFrame(rows)

    c1, c2, c3, c4 = st.columns(4)
    failed = int((summary["status"] == "FAILED").sum())
    within = int(summary["freshness"].isin(["OK", "UNKNOWN"]).sum())
    with c1:
        card("Pipelines", str(len(summary)), status="info")
    with c2:
        card("Failed", str(failed), status="fail" if failed else "ok")
    with c3:
        card(
            "Within SLA",
            f"{within}/{len(summary)}",
            status="ok" if within == len(summary) else "warn",
        )
    with c4:
        card(
            "Worst Trust",
            f"{summary['trust'].min()}/100",
            status="ok" if summary["trust"].min() >= 75 else "warn",
        )

    left, right = st.columns([1.2, 1])
    with left:
        chart_df = filtered.copy()
        chart_df["duration_minutes"] = (
            pd.to_numeric(chart_df["duration_seconds"], errors="coerce") / 60
        )
        chart_df = chart_df.sort_values("duration_minutes", ascending=True)
        fig = go.Figure()
        fig.add_bar(
            x=chart_df["duration_minutes"],
            y=chart_df["pipeline_name"].astype(str),
            orientation="h",
            marker={
                "color": [
                    STATUS_COLOR.get(str(s).upper(), token("unknown"))
                    for s in chart_df["status"]
                ],
                "cornerradius": 3,
            },
            text=[str(s).upper() for s in chart_df["status"]],
            textposition="auto",
            hovertemplate="Pipeline %{y}<br>Duration: %{x:.1f} min<br>Status: %{text}<extra></extra>",
        )
        charts.add_reference_line(
            fig, axis="x", value=90, label="SLA 90m", color=token("warn")
        )
        fig.update_layout(xaxis_title="duration (minutes)", yaxis_title="")
        charts.render(charts._base(fig, title="Run Duration by Pipeline"))
    with right:
        mix = summary["status"].value_counts().reset_index()
        mix.columns = ["status", "count"]
        charts.status_bars(
            mix,
            names="status",
            values="count",
            title="Pipeline Status Mix",
            color_map=STATUS_COLOR,
        )

    st.dataframe(
        summary.sort_values(["status", "pipeline_name"])[
            [
                "pipeline_name",
                "status",
                "freshness",
                "started_at",
                "finished_at",
                "duration",
                "trust",
                "grade",
                "error_message",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
    layout.how_to_read(
        VIEW,
        f"Freshness SLA: {config.BATCH_STALE_AFTER_SECONDS / 3600:.0f}h. Trust score deducts for failed/stale runs. Times in {config.DISPLAY_TZ_LABEL}.",
    )
