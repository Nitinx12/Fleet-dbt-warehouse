"""Control > Overview: truthful operational summary."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import config
from dashboard.data.reader import read_view
from dashboard.domain.live import resolve_state
from dashboard.domain.overview_metrics import classify_duration, overview_metrics
from dashboard.domain.status import normalize_status
from dashboard.helpers import charts, components, layout
from dashboard.helpers.clock import now
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import duration_seconds, format_age, format_ist
from dashboard.helpers.theme import token

VIEW = "audit.v_batch_summary"
HISTORY_VIEW = "audit.v_stream_health_history"
RECON_VIEW = "audit.v_reconciliation_latest"


def _stream_age(row: pd.Series) -> float | None:
    observed = pd.to_datetime(row.get("observed_at"), utc=True, errors="coerce")
    if pd.isna(observed):
        return None
    return max(0.0, (pd.Timestamp(now()) - observed).total_seconds())


def _stream_status(age: float | None) -> str:
    if age is None:
        return "unknown"
    if age >= config.STREAM_FRESHNESS_FAIL_SECONDS:
        return "fail"
    if age >= config.STREAM_FRESHNESS_WARN_SECONDS:
        return "warn"
    return "ok"


def _rate_status(value: float | None, *, ok: float, warn: float) -> str:
    if value is None:
        return "unknown"
    if value >= ok:
        return "ok"
    if value >= warn:
        return "warn"
    return "fail"


def reconciliation_mismatches(frame: pd.DataFrame, dag_id: str | None = None) -> int | None:
    """Count out-of-tolerance targets from the latest-per-target feed."""
    if frame.empty or "status" not in frame:
        return None
    selected = frame
    if dag_id and dag_id != "All DAGs" and "airflow_dag_id" in frame:
        selected = frame[frame["airflow_dag_id"].astype(str) == dag_id]
    return int(selected["status"].astype(str).str.upper().eq("MISMATCH").sum())


def _duration_chart(trend: pd.DataFrame) -> None:
    points = [
        (str(row.label), classify_duration(row.status, row.duration_seconds))
        for row in trend.itertuples(index=False)
    ]
    measured = [(label, point) for label, point in points if point.minutes is not None]
    unavailable = [(label, point) for label, point in points if point.minutes is None]
    fig = go.Figure()
    if measured:
        fig.add_bar(
            x=[label for label, _ in measured],
            y=[point.minutes for _, point in measured],
            marker={
                "color": [
                    token(normalize_status(point.status)) for _, point in measured
                ],
                "cornerradius": 3,
            },
            hovertemplate="%{x}<br>Duration: %{y:.2f} min<extra></extra>",
            name="duration",
        )
    if unavailable:
        fig.add_bar(
            x=[label for label, _ in unavailable],
            y=[0.05] * len(unavailable),
            marker={"color": token("unknown"), "pattern": {"shape": "/"}},
            text=[point.status for _, point in unavailable],
            textposition="middle center",
            textfont={"color": token("text")},
            hovertemplate="%{x}<br>Duration unavailable<extra></extra>",
            name="unavailable",
        )
    if len(measured) >= charts.MIN_TREND_POINTS:
        rolling = (
            pd.Series([point.minutes for _, point in measured], dtype=float)
            .rolling(3, min_periods=3)
            .mean()
        )
        fig.add_scatter(
            x=[label for label, _ in measured],
            y=rolling,
            mode="lines",
            connectgaps=False,
            name="3-run average",
            line={"color": token("info"), "width": 2},
            hovertemplate="3-run average: %{y:.2f} min<extra></extra>",
        )
        fig.add_scatter(
            x=[measured[-1][0]],
            y=[measured[-1][1].minutes],
            mode="markers+text",
            text=[f"{measured[-1][1].minutes:.1f} min"],
            textposition="top center",
            marker={"color": token("ok"), "size": 8},
            showlegend=False,
            hovertemplate="Latest: %{y:.2f} min<extra></extra>",
        )
    fig.update_layout(bargap=0.25, hovermode="x unified", yaxis_title="minutes")
    fig.update_xaxes(
        title_text=f"batch start ({config.DISPLAY_TZ_LABEL})", showgrid=False
    )
    charts.render(charts._base(fig, title=""))


def _run_history(strip: pd.DataFrame) -> None:
    ordered = strip.sort_values("started_at", ascending=True)
    if not charts.enough_history(ordered):
        components.empty_state("Need at least 3 runs for the history strip.")
        return
    labels = [
        pd.to_datetime(value, utc=True)
        .tz_convert(config.DISPLAY_TZ)
        .strftime("%d %b %H:%M")
        for value in ordered["started_at"]
    ]
    statuses = ordered["status"].astype(str).str.upper()
    fig = go.Figure()
    fig.add_bar(
        x=list(range(1, len(ordered) + 1)),
        y=[1] * len(ordered),
        marker={
            "color": [token(normalize_status(s)) for s in statuses],
            "cornerradius": 2,
        },
        customdata=[[label, status] for label, status in zip(labels, statuses)],
        hovertemplate="%{customdata[0]} "
        + config.DISPLAY_TZ_LABEL
        + "<br>%{customdata[1]}<extra></extra>",
        showlegend=False,
    )
    fig.update_layout(
        bargap=0.08,
        height=charts.HISTORY_STRIP_HEIGHT,
        margin={"l": 0, "r": 0, "t": 4, "b": 4},
    )
    fig.update_xaxes(
        showticklabels=False,
        showgrid=False,
        zeroline=False,
        title_text="oldest → newest",
    )
    fig.update_yaxes(showticklabels=False, showgrid=False, zeroline=False)
    charts.render(fig, static=True)


def _stream_card(latest: pd.DataFrame, history: pd.DataFrame) -> None:
    if latest.empty:
        components.empty_state(
            "Stream freshness N/A: no stream health rows were returned."
        )
        return
    row = latest.sort_values("observed_at", ascending=False).iloc[0]
    age = _stream_age(row)
    state = _stream_status(age)
    label = duration_seconds(age)
    plot = history.copy()
    if "newest_event_age_seconds" in plot:
        plot["value"] = pd.to_numeric(plot["newest_event_age_seconds"], errors="coerce")
        plot = plot.sort_values("observed_at").dropna(subset=["value"])
    else:
        plot = pd.DataFrame()
    spark = (
        plot["value"].tolist() if charts.enough_history(plot, column="value") else None
    )
    components.kpi_card(
        "Stream freshness",
        label,
        status=state,
        help_text=f"Threshold: {config.STREAM_FRESHNESS_WARN_SECONDS} s warn / {config.STREAM_FRESHNESS_FAIL_SECONDS} s fail",
        stale=state in {"warn", "fail"},
        spark=spark,
        key="overview_stream_freshness",
    )
    if spark is None:
        components.empty_state("Not enough history yet for the lag sparkline.")


def render(frame: pd.DataFrame) -> None:
    metrics = overview_metrics(frame, now=now())
    info = resolve_state(
        demo=config.demo_enabled(),
        newest_at=metrics.latest_at,
        threshold_seconds=config.BATCH_STALE_AFTER_SECONDS,
    )
    layout.page_header(
        "Overview",
        "Operational view across batch, DQ, reconciliation and stream health.",
        state=info,
        page_key="overview",
    )
    state = sidebar_filters(frame, page_key="overview")
    filtered = apply_filters(frame, state)
    dag_options = sorted(filtered["airflow_dag_id"].dropna().astype(str).unique())
    default_dag = "fleet_daily_load" if "fleet_daily_load" in dag_options else (dag_options[0] if dag_options else "All DAGs")
    selected_dag = st.selectbox("DAG", ["All DAGs", *dag_options], index=["All DAGs", *dag_options].index(default_dag), key="overview_dag")
    if selected_dag != "All DAGs":
        filtered = filtered[filtered["airflow_dag_id"].astype(str) == selected_dag]
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        components.empty_state("No batch summary data in selected filters.")
        return

    stream = read_view("audit.v_stream_health_latest")
    history = read_view(HISTORY_VIEW)
    recon = read_view(RECON_VIEW)
    streamf = stream.frame if stream.ok else pd.DataFrame()
    historyf = history.frame if history.ok else pd.DataFrame()

    recon_count = reconciliation_mismatches(
        recon.frame if recon.ok else pd.DataFrame(), selected_dag
    )
    metrics = overview_metrics(filtered, now=now(), recon_mismatches=recon_count)
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        status = metrics.latest_status or "N/A"
        components.kpi_card(
            "Latest batch",
            status,
            status=normalize_status(status),
            help_text=format_ist(metrics.latest_at),
            key="overview_latest_batch",
        )
        st.caption(f"at {format_ist(metrics.latest_at)}")
    with k2:
        value = (
            "N/A" if metrics.success_rate is None else f"{metrics.success_rate:.1f}%"
        )
        components.kpi_card(
            "Success rate",
            value,
            status=_rate_status(
                metrics.success_rate,
                ok=config.SUCCESS_RATE_OK_PCT,
                warn=config.SUCCESS_RATE_WARN_PCT,
            ),
            key="overview_success_rate",
        )
    with k3:
        value = "N/A" if metrics.failed_batches is None else str(metrics.failed_batches)
        components.kpi_card(
            "Failed batches",
            value,
            status="fail" if metrics.failed_batches else "ok",
            key="overview_failed_batches",
        )
    with k4:
        value = (
            "N/A" if metrics.dq_pass_rate is None else f"{metrics.dq_pass_rate:.1f}%"
        )
        components.kpi_card(
            "DQ pass rate",
            value,
            status=_rate_status(
                metrics.dq_pass_rate,
                ok=config.DQ_PASS_RATE_OK_PCT,
                warn=config.DQ_PASS_RATE_WARN_PCT,
            ),
            help_text="From rows with DQ checks only",
            key="overview_dq_pass_rate",
        )
    with k5:
        value = (
            "N/A" if metrics.recon_mismatches is None else str(metrics.recon_mismatches)
        )
        components.kpi_card(
            "Recon mismatches",
            value,
            status="unknown"
            if metrics.recon_mismatches is None
            else "fail"
            if metrics.recon_mismatches
            else "ok",
            help_text="Latest check per reconciliation target",
            key="overview_recon_mismatches",
        )
    with k6:
        score = "N/A" if metrics.trust_score is None else f"{metrics.trust_score}/100"
        components.kpi_card(
            "Trust score",
            score,
            status=metrics.trust_status,
            help_text=metrics.trust_detail,
            key="overview_trust_score",
        )

    with components.section_card(
        "Duration, history and stream freshness",
        subtitle=f"Batch start times in {config.DISPLAY_TZ_LABEL}",
        info="Grey hatched bars mean running or null duration, not zero.",
    ):
        left, mid, right = st.columns([1.3, 1, 1])
        with left:
            trend = filtered.copy()
            trend["started_at"] = pd.to_datetime(
                trend["started_at"], utc=True, errors="coerce"
            )
            trend["label"] = (
                trend["started_at"]
                .dt.tz_convert(config.DISPLAY_TZ)
                .dt.strftime("%d %b %H:%M")
            )
            trend = trend.dropna(subset=["started_at"]).sort_values("started_at")
            _duration_chart(trend)
        with mid:
            _run_history(filtered)
        with right:
            _stream_card(streamf, historyf)

    with components.section_card(
        "Recent batches", subtitle=f"Started at in {config.DISPLAY_TZ_LABEL}"
    ):
        latest_rows = (
            filtered.sort_values("started_at", ascending=False)
            .head(10)[
                [
                    "batch_id",
                    "airflow_dag_id",
                    "status",
                    "started_at",
                    "duration_seconds",
                    "dq_checks_failed",
                    "recon_mismatches",
                ]
            ]
            .copy()
        )
        latest_rows["started_at"] = latest_rows["started_at"].map(format_ist)
        st.dataframe(latest_rows, width="stretch", hide_index=True)

    with components.section_card(
        "Attention",
        info="Only real current failures and threshold breaches appear here.",
    ):
        needs = []
        if metrics.failed_batches:
            needs.append(f"{metrics.failed_batches} failed batch(es)")
        if info.state.value == "STALE":
            needs.append(f"Data is {format_age(info.age_seconds)} old")
        latest_stream = (
            streamf.sort_values("observed_at", ascending=False).iloc[0]
            if not streamf.empty
            else None
        )
        if latest_stream is not None and _stream_status(_stream_age(latest_stream)) in {
            "warn",
            "fail",
        }:
            needs.append("Stream freshness outside threshold")
        if metrics.failed_batches:
            components.notify_once(
                "overview_failures",
                f"{metrics.failed_batches} failed batch(es) detected",
            )
        else:
            components.clear_notice("overview_failures")
        if needs:
            components.activity_feed(
                [{"time": "now", "status": "fail", "message": item} for item in needs]
            )
        else:
            components.activity_feed(
                [{"time": "now", "status": "ok", "message": "Nothing needs attention"}]
            )

    layout.how_to_read(VIEW, info.caption)
