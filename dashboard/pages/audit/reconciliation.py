"""Reconciliation differences by target object."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import config
from dashboard.data.reader import read_view
from dashboard.helpers import charts, layout
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import format_ist
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import token

VIEW = "audit.v_reconciliation_latest"
STREAM_VIEW = "audit.v_stream_delivery_latest"


def _stream_results() -> None:
    result = read_view(STREAM_VIEW)
    st.subheader("Stream delivery reconciliation")
    if not result.ok:
        layout.empty("Stream delivery reconciliation is unavailable.")
        return
    if result.frame.empty:
        layout.empty("No delivery reconciliation has run.")
        return
    show = result.frame[
        ["batch_id", "cutoff_at", "deferred_ids", "status", "delivery_ids"]
    ].copy()
    show["cutoff_at"] = show["cutoff_at"].map(format_ist)
    st.dataframe(show, hide_index=True, width="stretch")


def render(frame: pd.DataFrame) -> None:
    layout.page_header(
        "Reconciliation",
        "Ingestion, publication, and stream delivery reconciliation.",
    )
    _stream_results()
    if "source_system" in frame:
        frame = frame[frame["source_system"] != "stream"]
    state = sidebar_filters(frame, page_key="audit_recon")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No reconciliation results in selected filters.")
        return

    f = filtered.copy()
    f["difference_pct"] = pd.to_numeric(f["difference_pct"], errors="coerce").fillna(
        0.0
    )
    f["tolerance_pct"] = pd.to_numeric(f["tolerance_pct"], errors="coerce").fillna(0.0)
    f["status"] = f["status"].astype(str).str.upper()
    mismatches = int(f["status"].eq("MISMATCH").sum())

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        card("Targets", str(len(f)), status="info")
    with c2:
        card("Mismatches", str(mismatches), status="fail" if mismatches else "ok")
    with c3:
        card(
            "Max Diff",
            f"{f['difference_pct'].max():.2f}%",
            status="fail" if mismatches else "ok",
        )
    with c4:
        card(
            "Within Tolerance",
            f"{int((f['difference_pct'] <= f['tolerance_pct']).sum())}/{len(f)}",
            status="ok" if mismatches == 0 else "warn",
        )

    left, right = st.columns([1.4, 1])
    with left:
        fig = go.Figure()
        tol = float(f["tolerance_pct"].max()) if not f.empty else 0.0
        charts.add_band(
            fig, axis="y", start=0.0, end=tol, color=token("ok"), label="tolerance"
        )
        fig.add_bar(
            x=f["target_object"].astype(str),
            y=f["difference_pct"],
            marker={
                "color": [
                    token("fail") if s == "MISMATCH" or d > t else token("ok")
                    for s, d, t in zip(
                        f["status"], f["difference_pct"], f["tolerance_pct"]
                    )
                ],
                "cornerradius": 3,
            },
            hovertemplate="%{x}<br>Diff: %{y:.2f}%<extra></extra>",
        )
        fig.update_layout(xaxis_title="target", yaxis_title="difference %")
        charts.render(charts._base(fig, title="Difference % by Target"))
    with right:
        mix = f["status"].value_counts().reset_index()
        mix.columns = ["status", "count"]
        charts.status_bars(
            mix,
            names="status",
            values="count",
            title="Reconciliation Status",
            color_map={"MATCH": token("ok"), "MISMATCH": token("fail")},
        )

    show = f.sort_values(["status", "difference_pct"], ascending=[True, False])[
        [
            "checked_at",
            "pipeline_name",
            "target_layer",
            "target_object",
            "source_row_count",
            "target_row_count",
            "difference_pct",
            "tolerance_pct",
            "status",
            "message",
        ]
    ].copy()
    show["checked_at"] = show["checked_at"].map(format_ist)
    st.dataframe(show, width="stretch", hide_index=True)
    layout.how_to_read(
        VIEW,
        f"Bars show row-count difference %. Shaded band is tolerance; red bars exceed tolerance or mismatch. Times in {config.DISPLAY_TZ_LABEL}.",
    )
