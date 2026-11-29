"""Recent redacted pipeline errors."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.helpers import layout
from dashboard.helpers.filters import (
    active_filter_summary,
    apply_filters,
    sidebar_filters,
)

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
    c1.metric("Errors", len(filtered))
    c2.metric("Open", int((~filtered["is_resolved"].fillna(False).astype(bool)).sum()))
    c3.metric(
        "Critical",
        int(filtered["severity"].astype(str).str.upper().eq("CRITICAL").sum()),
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
    st.dataframe(show, use_container_width=True, hide_index=True)
    layout.how_to_read(
        VIEW,
        "Error messages are redacted in the view. Use batch/task context to investigate; do not copy secrets into tickets.",
    )
