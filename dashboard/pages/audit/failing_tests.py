"""Currently failing dbt/DQ checks."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard import config
from dashboard.helpers import layout
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)
from dashboard.helpers.format import format_ist
from dashboard.helpers.kpi import card

VIEW = "audit.v_data_quality_results"


def render(frame: pd.DataFrame) -> None:
    layout.page_header(
        "Failing tests now",
        "Latest failing/warn/error checks grouped by model from audit.v_data_quality_results.",
    )
    state = sidebar_filters(frame, page_key="audit_failing")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No data-quality results in the selected range/filters.")
        layout.how_to_read(
            VIEW, "Shows checks with FAIL/ERROR/WARN status in the selected range."
        )
        return

    bad = filtered[
        filtered["status"].astype(str).str.upper().isin(["FAIL", "ERROR", "WARN"])
    ].copy()
    if bad.empty:
        layout.empty("No failing or warning checks in the selected range.")
        layout.how_to_read(VIEW, "No FAIL/WARN/ERROR checks found for current filters.")
        return

    bad["status"] = bad["status"].astype(str).str.upper()
    c1, c2, c3 = st.columns(3)
    with c1:
        card(
            "Failing/Error",
            str(int(bad["status"].isin(["FAIL", "ERROR"]).sum())),
            status="fail",
        )
    with c2:
        card("Warnings", str(int(bad["status"].eq("WARN").sum())), status="warn")
    with c3:
        card("Affected models", str(bad["target_table"].nunique()), status="info")

    show = bad.sort_values(["status", "checked_at"], ascending=[True, False])[
        [
            "checked_at",
            "batch_id",
            "layer",
            "target_table",
            "check_name",
            "severity",
            "status",
            "failing_rows",
            "message",
        ]
    ]
    show = show.copy()
    show["checked_at"] = show["checked_at"].map(format_ist)
    st.dataframe(show, width="stretch", hide_index=True)
    layout.how_to_read(
        VIEW,
        f"Table shows non-passing checks only. Times in {config.DISPLAY_TZ_LABEL}. No row values or PII are displayed; messages come from audit views.",
    )
