"""Open/resolved detention alerts."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard import config
from dashboard.helpers import charts, layout, live
from dashboard.helpers.clock import now
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import duration_seconds
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import token

VIEW = "realtime.v_alerts_open"


def render(frame: pd.DataFrame) -> None:
    paused = bool(st.session_state.get("rt_alerts_pause", False))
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
        "Open alerts",
        "Detention alerts from realtime.v_alerts_open.",
        page_key="rt_alerts",
        show_pause=True,
        paused=paused,
    )
    if config.demo_enabled():
        st.caption("Replay of recorded events, not live.")
    state = sidebar_filters(frame, page_key="rt_alerts")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No alerts in selected range.")
        return

    f = filtered.copy()
    f["age_minutes"] = (
        (
            pd.Timestamp(now())
            - pd.to_datetime(f["opened_at"], utc=True, errors="coerce")
        )
        .dt.total_seconds()
        .clip(lower=0)
        .div(60)
    )
    f["status"] = f["status"].astype(str).str.upper()
    open_df = f[f["status"] == "OPEN"]
    open_count = len(open_df)
    resolved = int(f["status"].eq("RESOLVED").sum())
    oldest = (
        open_df["age_minutes"].max()
        if not open_df["age_minutes"].dropna().empty
        else None
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        card("Open Alerts", str(open_count), status="fail" if open_count else "ok")
    with c2:
        card("Resolved", str(resolved), status="ok")
    with c3:
        card(
            "Oldest Open",
            duration_seconds(None if oldest is None else oldest * 60),
            status="warn" if open_count else "ok",
        )
    with c4:
        card("Total", str(len(f)), status="info")

    a, b = st.columns(2)
    with a:
        mix = f["status"].value_counts().reset_index()
        mix.columns = ["status", "count"]
        charts.status_bars(
            mix,
            names="status",
            values="count",
            title="Alert Status Mix",
            color_map={"OPEN": token("fail"), "RESOLVED": token("ok")},
        )
    with b:
        if "severity" in f.columns and f["severity"].notna().any():
            sev = f["severity"].astype(str).str.upper().value_counts().reset_index()
            sev.columns = ["severity", "count"]
            fig = px.bar(
                sev,
                x="severity",
                y="count",
                color="severity",
                color_discrete_map={
                    "HIGH": token("fail"),
                    "MEDIUM": token("warn"),
                    "LOW": token("info"),
                    "CRITICAL": token("fail"),
                },
            )
            fig.update_traces(
                marker={"cornerradius": 3}, hovertemplate="%{x}: %{y:,}<extra></extra>"
            )
            charts.render(charts._base(fig, title="Alerts by Severity"))
        else:
            age_plot = (
                open_df.dropna(subset=["age_minutes"])
                .sort_values("age_minutes", ascending=False)
                .head(15)
            )
            if not age_plot.empty:
                label_col = (
                    "truck_id"
                    if "truck_id" in age_plot.columns
                    else age_plot.columns[0]
                )
                fig = px.bar(
                    age_plot,
                    x="age_minutes",
                    y=age_plot[label_col].astype(str),
                    orientation="h",
                    color_discrete_sequence=[token("fail")],
                )
                fig.update_traces(marker={"cornerradius": 3})
                fig.update_layout(xaxis_title="age (minutes)", yaxis_title="")
                fig.update_yaxes(autorange="reversed")
                charts.render(charts._base(fig, title="Oldest Open Alerts"))

    st.dataframe(
        f.sort_values(["status", "age_minutes"], ascending=[True, False]),
        width="stretch",
        hide_index=True,
    )
    layout.how_to_read(
        VIEW, "Open alerts sorted by age. Resolved alerts retained for audit context."
    )
