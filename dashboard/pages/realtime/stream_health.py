"""Realtime stream health."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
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
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import rgba, token

VIEW = "audit.v_stream_health_latest"
HISTORY_VIEW = "audit.v_stream_health_history"


def _status(row: pd.Series) -> str:
    lag = pd.to_numeric(row.get("partition_lag"), errors="coerce")
    age = pd.to_numeric(row.get("newest_event_age_seconds"), errors="coerce")
    bad = (pd.notna(lag) and lag >= config.STREAM_LAG_FAIL_SECONDS) or (
        pd.notna(age) and age >= config.STREAM_FRESHNESS_FAIL_SECONDS
    )
    warn = (pd.notna(lag) and lag >= config.STREAM_LAG_WARN_SECONDS) or (
        pd.notna(age) and age >= config.STREAM_FRESHNESS_WARN_SECONDS
    )
    if bad:
        return "fail"
    if warn:
        return "warn"
    return "ok"


def render(frame: pd.DataFrame) -> None:
    paused = bool(st.session_state.get("rt_health_pause", False))
    interval = live.refresh_interval(paused=paused)
    if hasattr(st, "fragment"):

        @st.fragment(run_every=interval)
        def _inner() -> None:
            _render(frame, paused=paused)

        _inner()
    else:
        _render(frame, paused=paused)


def _render(frame: pd.DataFrame, *, paused: bool = False) -> None:
    from dashboard.data.reader import read_view

    layout.page_header(
        "Stream health",
        "Live stream health from audit.v_stream_health_* views.",
        page_key="rt_health",
        show_pause=True,
        paused=paused,
    )
    if config.demo_enabled():
        st.caption("Replay of recorded events, not live.")

    state = sidebar_filters(frame, page_key="rt_health")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    hist = read_view(HISTORY_VIEW)
    hist_frame = apply_filters(hist.frame, state) if hist.ok else pd.DataFrame()

    if filtered.empty:
        layout.empty(
            "Speed layer is not running or has no health records in selected range."
        )
        layout.how_to_read(VIEW, "Missing stream health is unavailable, never healthy.")
        return

    row = filtered.sort_values("observed_at", ascending=False).iloc[0]
    status = _status(row)
    lag = pd.to_numeric(row.get("partition_lag"), errors="coerce")
    age = pd.to_numeric(row.get("newest_event_age_seconds"), errors="coerce")

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        card(
            "Status",
            status.upper(),
            status=status,
            hint=str(row.get("stream_name", "")),
        )
    with k2:
        card(
            "Partition Lag",
            "-" if pd.isna(lag) else f"{int(lag):,}",
            status="ok"
            if pd.isna(lag) or lag < config.STREAM_LAG_WARN_SECONDS
            else "warn"
            if lag < config.STREAM_LAG_FAIL_SECONDS
            else "fail",
        )
    with k3:
        card(
            "Event Age",
            "-" if pd.isna(age) else f"{float(age):.0f}s",
            status="ok"
            if pd.isna(age) or age < config.STREAM_FRESHNESS_WARN_SECONDS
            else "warn"
            if age < config.STREAM_FRESHNESS_FAIL_SECONDS
            else "fail",
        )
    with k4:
        card(
            "Rows Raw",
            f"{int(pd.to_numeric(row.get('rows_raw', 0), errors='coerce') or 0):,}",
            status="info",
        )
    with k5:
        card(
            "Observed",
            format_ist(row.get("observed_at"), with_tz=False),
            status="unknown",
            hint=config.DISPLAY_TZ_LABEL,
        )

    c1, c2 = st.columns([1.3, 1])
    with c1:
        if not charts.enough_history(hist_frame):
            layout.empty(
                "Need at least 3 observations for the lag and freshness trend."
            )
        else:
            plot = hist_frame.copy()
            plot["observed_at"] = pd.to_datetime(
                plot["observed_at"], utc=True, errors="coerce"
            ).dt.tz_convert(config.DISPLAY_TZ)
            plot["partition_lag"] = pd.to_numeric(
                plot.get("partition_lag"), errors="coerce"
            )
            plot["newest_event_age_seconds"] = pd.to_numeric(
                plot.get("newest_event_age_seconds"), errors="coerce"
            )
            plot = plot.dropna(
                subset=["observed_at", "newest_event_age_seconds"]
            ).sort_values("observed_at")
            if charts.enough_history(plot, column="newest_event_age_seconds"):
                fig = go.Figure()
                fig.add_trace(
                    go.Scatter(
                        x=plot["observed_at"],
                        y=plot["newest_event_age_seconds"],
                        name="Event age (s)",
                        line={"color": token("info"), "width": 2},
                        fill="tozeroy",
                        fillcolor=rgba(token("info"), 0.08),
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=plot["observed_at"],
                        y=plot["partition_lag"],
                        name="Partition lag",
                        yaxis="y2",
                        line={"color": token("warn"), "width": 2},
                    )
                )
                charts.add_reference_line(
                    fig,
                    axis="y",
                    value=config.STREAM_FRESHNESS_WARN_SECONDS,
                    label="warn",
                    color=token("warn"),
                )
                charts.add_reference_line(
                    fig,
                    axis="y",
                    value=config.STREAM_FRESHNESS_FAIL_SECONDS,
                    label="fail",
                    color=token("fail"),
                )
                charts.emphasize_last(
                    fig,
                    x=plot["observed_at"].iloc[-1],
                    y=float(plot["newest_event_age_seconds"].iloc[-1]),
                    label="latest",
                    color="info",
                )
                fig.update_layout(
                    yaxis={"title": "event age (s)"},
                    yaxis2={"title": "lag", "overlaying": "y", "side": "right"},
                    xaxis_title=f"observed at ({config.DISPLAY_TZ_LABEL})",
                )
                charts.render(charts._base(fig, title="Lag & Freshness Timeline"))
            else:
                layout.empty(
                    "Need at least 3 usable freshness observations for the trend."
                )
    with c2:
        mix = filtered.copy()
        mix["status"] = mix.apply(_status, axis=1).str.upper()
        counts = mix["status"].value_counts().reset_index()
        counts.columns = ["status", "count"]
        charts.status_bars(
            counts,
            names="status",
            values="count",
            title="Stream Status Mix",
            color_map={"OK": token("ok"), "WARN": token("warn"), "FAIL": token("fail")},
        )

    if not hist_frame.empty:
        mix = hist_frame.copy()
        for col in [
            "rows_raw",
            "rows_window",
            "rows_alert",
            "rejected",
            "late_dropped",
        ]:
            mix[col] = pd.to_numeric(mix.get(col, 0), errors="coerce").fillna(0)
        totals = (
            mix[["rows_raw", "rows_window", "rows_alert", "rejected", "late_dropped"]]
            .sum()
            .reset_index()
        )
        totals.columns = ["metric", "value"]
        totals = totals[totals["value"] > 0]
        fig = px.bar(
            totals,
            x="metric",
            y="value",
            color="metric",
            color_discrete_map={
                "rows_raw": token("info"),
                "rows_window": token("audit"),
                "rows_alert": token("warn"),
                "rejected": token("fail"),
                "late_dropped": token("unknown"),
            },
        )
        fig.update_traces(
            marker={"cornerradius": 3}, hovertemplate="%{x}: %{y:,}<extra></extra>"
        )
        fig.update_layout(xaxis_title="", yaxis_title="count")
        charts.render(
            charts._base(fig, title="Stream Volume Mix", height=charts.SECONDARY_HEIGHT)
        )
        show = hist_frame.sort_values("observed_at", ascending=False).copy()
        show["observed_at"] = show["observed_at"].map(format_ist)
        st.dataframe(show, width="stretch", hide_index=True)

    layout.how_to_read(
        f"{VIEW}, {HISTORY_VIEW}",
        "Auto-refresh every 10s when enabled. Thresholds from config; missing data is unavailable.",
    )
