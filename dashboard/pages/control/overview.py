"""Control > Overview: truthful operational summary."""

from __future__ import annotations

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import config
from dashboard.data.reader import read_view
from dashboard.domain.live import resolve_state
from dashboard.domain.overview_metrics import classify_duration, overview_metrics
from dashboard.helpers import charts, layout
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import format_age
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import TOKENS

VIEW = "audit.v_batch_summary"
HISTORY_VIEW = "audit.v_stream_health_history"


def _status_color(status: str) -> str:
    s = str(status).upper()
    if s in {"SUCCEEDED", "OK", "PASS", "MATCH"}:
        return TOKENS["ok"]
    if s in {"FAILED", "FAIL", "ERROR", "MISMATCH"}:
        return TOKENS["fail"]
    if s == "RUNNING":
        return TOKENS["info"]
    return TOKENS["warn"]


def _stream_age(row: pd.Series) -> float | None:
    value = pd.to_numeric(pd.Series([row.get("newest_event_age_seconds")]), errors="coerce").iloc[0]
    return None if pd.isna(value) else float(value)


def _stream_status(age: float | None) -> str:
    if age is None:
        return "unknown"
    if age >= config.STREAM_FRESHNESS_FAIL_SECONDS:
        return "fail"
    if age >= config.STREAM_FRESHNESS_WARN_SECONDS:
        return "warn"
    return "ok"


def _duration_chart(trend: pd.DataFrame) -> None:
    points = [
        classify_duration(row.status, row.duration_seconds)
        for row in trend.itertuples(index=False)
    ]
    measured = [p for p in points if p.minutes is not None]
    unavailable = [p for p in points if p.minutes is None]
    fig = go.Figure()
    if measured:
        fig.add_bar(
            x=[p.label for p in measured],
            y=[p.minutes for p in measured],
            marker={"color": [_status_color(p.status) for p in measured], "cornerradius": 4},
            hovertemplate="%{x}<br>Duration: %{y:.2f} min<extra></extra>",
            name="duration",
        )
    if unavailable:
        fig.add_bar(
            x=[p.label for p in unavailable],
            y=[0.05] * len(unavailable),
            marker={"color": TOKENS["unknown"], "pattern": {"shape": "/"}},
            text=[p.label for p in unavailable],
            textposition="middle center",
            textfont={"color": TOKENS["text"] if "text" in TOKENS else "#E6EAF0"},
            hovertemplate="%{x}<br>Duration unavailable<extra></extra>",
            name="unavailable",
        )
    if len(measured) >= charts.MIN_TREND_POINTS:
        rolling = pd.Series([p.minutes for p in measured], dtype=float).rolling(3, min_periods=3).mean()
        fig.add_scatter(
            x=[p.label for p in measured],
            y=rolling,
            mode="lines",
            connectgaps=False,
            name="3-run average",
            line={"color": TOKENS["info"], "width": 2},
            hovertemplate="3-run average: %{y:.2f} min<extra></extra>",
        )
        fig.add_scatter(
            x=[measured[-1].label],
            y=[measured[-1].minutes],
            mode="markers+text",
            text=[f"{measured[-1].minutes:.1f} min"],
            textposition="top center",
            marker={"color": TOKENS["ok"], "size": 8},
            showlegend=False,
            hovertemplate="Latest: %{y:.2f} min<extra></extra>",
        )
    fig.update_layout(bargap=0.25, hovermode="x unified", yaxis_title="minutes")
    fig.update_xaxes(title_text="batch start (IST)", showgrid=False)
    charts.render(charts._base(fig, title=""))


def _run_history(strip: pd.DataFrame) -> None:
    ordered = strip.sort_values("started_at", ascending=True)
    labels = [
        pd.to_datetime(value, utc=True).tz_convert(config.DISPLAY_TZ).strftime("%d %b %H:%M")
        for value in ordered["started_at"]
    ]
    statuses = ordered["status"].astype(str).str.upper()
    fig = go.Figure()
    fig.add_bar(
        x=list(range(1, len(ordered) + 1)),
        y=[1] * len(ordered),
        marker={"color": [_status_color(s) for s in statuses], "cornerradius": 2},
        customdata=[[label, status] for label, status in zip(labels, statuses)],
        hovertemplate="%{customdata[0]} IST<br>%{customdata[1]}<extra></extra>",
        showlegend=False,
    )
    fig.update_layout(bargap=0.08, height=72, margin={"l": 0, "r": 0, "t": 4, "b": 4})
    fig.update_xaxes(showticklabels=False, showgrid=False, zeroline=False, title_text="oldest → newest")
    fig.update_yaxes(showticklabels=False, showgrid=False, zeroline=False)
    charts.render(fig, static=True)


def _stream_card(latest: pd.DataFrame, history: pd.DataFrame) -> None:
    if latest.empty:
        layout.empty("Stream freshness N/A: no stream health rows were returned.")
        return
    row = latest.sort_values("observed_at", ascending=False).iloc[0]
    age = _stream_age(row)
    state = _stream_status(age)
    label = "N/A" if age is None else f"{age:.0f} s"
    card(
        "Stream freshness",
        label,
        status=state,
        hint=f"Threshold: {config.STREAM_FRESHNESS_WARN_SECONDS} s warn / {config.STREAM_FRESHNESS_FAIL_SECONDS} s fail",
    )
    layout.status_line(f"Status: {state.upper()} · {format_age(age)}")
    plot = history.copy()
    if plot.empty:
        layout.empty("Not enough history yet for the lag sparkline.")
        return
    plot["value"] = pd.to_numeric(plot.get("newest_event_age_seconds"), errors="coerce")
    plot = plot.sort_values("observed_at").dropna(subset=["value"])
    if not charts.enough_history(plot, column="value"):
        layout.empty("Not enough history yet for the lag sparkline.")
        return
    fig = go.Figure()
    fig.add_scatter(
        y=plot["value"],
        mode="lines",
        line={"color": TOKENS["info"], "width": 2},
        fill="tozeroy",
        fillcolor=f"{TOKENS['info']}22",
        hovertemplate="Age: %{y:.0f} s<extra></extra>",
    )
    fig.update_layout(height=charts.SPARKLINE_HEIGHT, margin={"l": 0, "r": 0, "t": 0, "b": 0})
    fig.update_xaxes(showticklabels=False, showgrid=False, zeroline=False)
    fig.update_yaxes(showticklabels=False, showgrid=False, zeroline=False)
    charts.render(fig, static=True)


def render(frame: pd.DataFrame) -> None:
    metrics = overview_metrics(frame, now=layout.now_ist())
    info = resolve_state(
        demo=config.demo_enabled(),
        newest_at=metrics.latest_at,
        threshold_seconds=config.BATCH_STALE_AFTER_SECONDS,
    )
    layout.page_header(
        "Overview",
        "Operational view across batch, DQ, reconciliation and stream health.",
        state=info,
    )
    state = sidebar_filters(frame, page_key="overview")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No batch summary data in selected filters.")
        return

    stream = read_view("audit.v_stream_health_latest")
    history = read_view(HISTORY_VIEW)
    streamf = stream.frame if stream.ok else pd.DataFrame()
    historyf = history.frame if history.ok else pd.DataFrame()

    metrics = overview_metrics(filtered, now=layout.now_ist())
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        status = metrics.latest_status or "UNKNOWN"
        layout.status_badge_html(_status_color(status), html.escape(status))
        st.caption(f"at {layout.format_ist(metrics.latest_at)} {config.DISPLAY_TZ_LABEL}")
    with k2:
        value = "N/A" if metrics.success_rate is None else f"{metrics.success_rate:.1f}%"
        card("Success rate", value, status="unknown" if metrics.success_rate is None else "ok")
    with k3:
        value = "N/A" if metrics.failed_batches is None else str(metrics.failed_batches)
        card("Failed batches", value, status="fail" if metrics.failed_batches else "ok")
    with k4:
        value = "N/A" if metrics.dq_pass_rate is None else f"{metrics.dq_pass_rate:.1f}%"
        card("DQ pass rate", value, status="unknown" if metrics.dq_pass_rate is None else "ok", hint="From rows with DQ checks only")
    with k5:
        value = "N/A" if metrics.recon_mismatches is None else str(metrics.recon_mismatches)
        card("Recon mismatches", value, status="unknown" if metrics.recon_mismatches is None else "fail" if metrics.recon_mismatches else "ok", hint="From rows with reconciliation counts only")
    with k6:
        score = "N/A" if metrics.trust_score is None else f"{metrics.trust_score}/100"
        card("Trust score", score, status=metrics.trust_status, hint=metrics.trust_detail)

    left, mid, right = st.columns([1.3, 1, 1])
    with left:
        trend = filtered.copy()
        trend["started_at"] = pd.to_datetime(trend["started_at"], utc=True, errors="coerce")
        trend["label"] = trend["started_at"].dt.tz_convert(config.DISPLAY_TZ).dt.strftime("%d %b %H:%M")
        trend = trend.sort_values("started_at")
        st.markdown("**Batch duration trend**")
        _duration_chart(trend)
    with mid:
        st.markdown("**Run history**")
        _run_history(filtered)
    with right:
        st.markdown("**Stream freshness**")
        _stream_card(streamf, historyf)

    c1, c2 = st.columns([1, 1])
    with c1:
        latest_rows = filtered.sort_values("started_at", ascending=False).head(10)
        st.markdown("**Recent batches**")
        st.dataframe(
            latest_rows[["batch_id", "airflow_dag_id", "status", "started_at", "duration_seconds", "dq_checks_failed", "recon_mismatches"]],
            hide_index=True,
        )
    with c2:
        st.markdown("**Attention**")
        needs = []
        if metrics.failed_batches:
            needs.append(f"{metrics.failed_batches} failed batch(es)")
        if info.state.value == "STALE":
            needs.append(f"Data is {format_age(info.age_seconds)} old")
        if _stream_status(None if streamf.empty else _stream_age(streamf.sort_values("observed_at", ascending=False).iloc[0])) in {"warn", "fail"}:
            needs.append("Stream freshness outside threshold")
        if needs:
            for item in needs:
                st.markdown(f"- {html.escape(item)}")
        else:
            layout.status_badge_html(TOKENS["ok"], "OK")
            st.caption("Nothing needs attention")

    layout.how_to_read(VIEW, info.caption)
