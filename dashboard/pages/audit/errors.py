"""Recent redacted pipeline errors."""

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

VIEW = "audit.v_errors_recent"


def render(frame: pd.DataFrame) -> None:
    layout.page_header(
        "Recent errors", "Redacted error records from audit.v_errors_recent."
    )
    state = sidebar_filters(frame, page_key="audit_errors")
    filtered = apply_filters(frame, state)
    layout.active_filters_line(active_filter_summary(state))
    if filtered.empty:
        layout.empty("No errors in the selected range/filters.")
        layout.how_to_read(
            VIEW,
            "Shows redacted error messages and resolution state. No row payloads or secrets are displayed.",
        )
        return

    c1, c2, c3 = st.columns(3)
    with c1:
        card("Errors", str(len(filtered)), status="info")
    with c2:
        card(
            "Open",
            str(int((~filtered["is_resolved"].fillna(False).astype(bool)).sum())),
            status="fail",
        )
    with c3:
        card(
            "Critical",
            str(int(filtered["severity"].astype(str).str.upper().eq("CRITICAL").sum())),
            status="warn",
        )

    show = filtered.sort_values("occurred_at", ascending=False)[
        [
            "occurred_at",
            "severity",
            "component",
            "pipeline_name",
            "task_id",
            "error_code",
            "error_message",
            "is_resolved",
        ]
    ]
    show = show.copy()
    show["occurred_at"] = show["occurred_at"].map(format_ist)
    st.dataframe(show, width="stretch", hide_index=True)
    layout.how_to_read(
        VIEW,
        f"Error messages are redacted in the view. Times in {config.DISPLAY_TZ_LABEL}. Use batch/task context to investigate; do not copy secrets into tickets.",
    )
