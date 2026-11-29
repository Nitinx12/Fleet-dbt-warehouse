"""Reconciliation differences by target object."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.helpers import charts, layout
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import TOKENS

VIEW = "audit.v_reconciliation_latest"


def render(frame: pd.DataFrame) -> None:
    layout.page_header("Reconciliation", "Source-vs-target reconciliation from audit.v_reconciliation_latest.")
    state = sidebar_filters(frame, page_key="audit_recon")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No reconciliation results in selected filters.")
        return

    f = filtered.copy()
    f["difference_pct"] = pd.to_numeric(f["difference_pct"], errors="coerce").fillna(0.0)
    f["tolerance_pct"] = pd.to_numeric(f["tolerance_pct"], errors="coerce").fillna(0.0)
    f["status"] = f["status"].astype(str).str.upper()
    mismatches = int(f["status"].eq("MISMATCH").sum())

    c1, c2, c3, c4 = st.columns(4)
    with c1: card("Targets", str(len(f)), status="info")
    with c2: card("Mismatches", str(mismatches), status="fail" if mismatches else "ok")
    with c3: card("Max Diff", f"{f['difference_pct'].max():.2f}%", status="fail" if mismatches else "ok")
    with c4: card("Within Tolerance", f"{int((f['difference_pct']<=f['tolerance_pct']).sum())}/{len(f)}", status="ok" if mismatches==0 else "warn")

    left, right = st.columns([1.4, 1])
    with left:
        fig = go.Figure()
        tol = float(f["tolerance_pct"].max()) if not f.empty else 0.0
        fig.add_hrect(y0=0, y1=tol, fillcolor="rgba(59,165,93,0.10)", line_width=0, annotation_text="tolerance")
        fig.add_bar(x=f["target_object"].astype(str), y=f["difference_pct"], marker_color=[TOKENS["fail"] if s=="MISMATCH" or d>t else TOKENS["ok"] for s,d,t in zip(f["status"],f["difference_pct"],f["tolerance_pct"])], hovertemplate="%{x}<br>Diff: %{y:.2f}%<extra></extra>")
        fig.update_layout(xaxis_title="target", yaxis_title="difference %")
        charts.render(charts._base(fig, title="Difference % by Target"))
    with right:
        mix = f["status"].value_counts().reset_index(); mix.columns=["status","count"]
        charts.donut(mix, names="status", values="count", title="Reconciliation Status", color_map={"MATCH":TOKENS["ok"],"MISMATCH":TOKENS["fail"]})

    st.dataframe(f.sort_values(["status","difference_pct"], ascending=[True,False])[["checked_at","pipeline_name","target_layer","target_object","source_row_count","target_row_count","difference_pct","tolerance_pct","status","message"]], use_container_width=True, hide_index=True)
    layout.how_to_read(VIEW, "Bars show row-count difference %. Shaded band is tolerance; red bars exceed tolerance or mismatch.")
