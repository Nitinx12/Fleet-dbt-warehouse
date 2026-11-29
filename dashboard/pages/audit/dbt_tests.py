"""Audit dbt test outcomes by run."""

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
from dashboard.helpers.kpi import card
from dashboard.helpers.theme import token

VIEW = "audit.v_data_quality_results"
STATUS_COLOR = {
    "PASS": token("ok"),
    "WARN": token("warn"),
    "FAIL": token("fail"),
    "ERROR": token("fail"),
    "SKIPPED": token("unknown"),
}


def render(frame: pd.DataFrame) -> None:
    layout.page_header(
        "dbt tests by run", "Live DQ/test outcomes from audit.v_data_quality_results."
    )
    state = sidebar_filters(frame, page_key="audit_dbt_tests")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No data-quality results in selected filters.")
        return

    f = filtered.copy()
    f["status"] = f["status"].astype(str).str.upper()
    f["checked_at"] = pd.to_datetime(
        f["checked_at"], utc=True, errors="coerce"
    ).dt.tz_convert(config.DISPLAY_TZ)
    latest_batch = f.sort_values("checked_at", ascending=False)["batch_id"].iloc[0]
    latest = f[f["batch_id"] == latest_batch]
    total = len(latest)
    passed = int(latest["status"].eq("PASS").sum())
    failed = int(latest["status"].isin(["FAIL", "ERROR"]).sum())
    warned = int(latest["status"].eq("WARN").sum())
    rate = (passed / total * 100) if total else 0

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        card(
            "Pass Rate",
            f"{rate:.1f}%",
            status="ok" if rate >= 95 else "warn" if rate >= 85 else "fail",
            hint=f"batch {latest_batch}",
        )
    with k2:
        card("Total Checks", f"{total:,}", status="info")
    with k3:
        card("Passed", f"{passed:,}", status="ok")
    with k4:
        card("Failed/Error", f"{failed:,}", status="fail" if failed else "ok")
    with k5:
        card("Warnings", f"{warned:,}", status="warn" if warned else "ok")

    c1, c2 = st.columns([1.4, 1])
    with c1:
        agg = (
            f.groupby(["batch_id", "status"], as_index=False)
            .size()
            .rename(columns={"size": "count"})
        )
        order = (
            f.sort_values("checked_at")["batch_id"]
            .astype(str)
            .drop_duplicates()
            .tolist()
        )
        fig = px.bar(
            agg,
            x=agg["batch_id"].astype(str),
            y="count",
            color="status",
            barmode="stack",
            color_discrete_map=STATUS_COLOR,
            title="Checks by Batch",
        )
        fig.update_layout(
            xaxis_title="batch_id",
            yaxis_title="checks",
            xaxis={"categoryorder": "array", "categoryarray": order},
        )
        fig.update_traces(
            marker={"cornerradius": 3},
            hovertemplate="Batch %{x}<br>%{fullData.name}: %{y:,}<extra></extra>",
        )
        charts.render(charts._base(fig, title="Checks by Batch"))
    with c2:
        mix = latest["status"].value_counts().reset_index()
        mix.columns = ["status", "count"]
        charts.status_bars(
            mix,
            names="status",
            values="count",
            title="Latest Batch Status Mix",
            color_map=STATUS_COLOR,
        )

    h1, h2 = st.columns(2)
    with h1:
        f["day"] = f["checked_at"].dt.strftime("%d %b %Hh")
        top_tables = f["target_table"].astype(str).value_counts().head(10).index
        hm_src = f[f["target_table"].astype(str).isin(top_tables)].copy()
        hm_src["status_n"] = (
            hm_src["status"]
            .map({"PASS": 1, "WARN": 0.5, "FAIL": 0, "ERROR": 0, "SKIPPED": 0.5})
            .fillna(0.5)
        )
        hm = hm_src.pivot_table(
            index="target_table", columns="day", values="status_n", aggfunc="mean"
        ).fillna(0.5)
        if not hm.empty:
            charts.heatmap(hm.iloc[:, -12:], title="DQ Heatmap (table x recent checks)")
    with h2:
        tables = (
            latest.assign(
                target_table=latest["target_table"].fillna("unknown").astype(str)
            )
            .groupby("target_table", as_index=False)
            .size()
            .rename(columns={"size": "checks"})
            .sort_values("checks", ascending=True)
        )
        charts.status_bars(
            tables,
            names="target_table",
            values="checks",
            title="Latest Checks by Table",
            color_map=None,
        )

    st.dataframe(
        f.sort_values(["checked_at", "check_name"], ascending=[False, True])[
            [
                "checked_at",
                "batch_id",
                "layer",
                "target_table",
                "check_name",
                "severity",
                "status",
                "failing_rows",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
    layout.how_to_read(
        VIEW,
        f"Stacked bars show batch outcomes, ranked bars show the latest mix and table counts, and the heatmap shows table health by recent checks in {config.DISPLAY_TZ_LABEL}.",
    )
