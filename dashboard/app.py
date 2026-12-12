"""Navigation shell: picks pages; views are read here except standalone Ask. No SQL here."""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dashboard import config
from dashboard.data import reader
from dashboard.helpers import layout, style
from dashboard.helpers.theme import register_template

SECTIONS: dict[str, dict[str, str]] = {
    "Control": {
        "Overview": "dashboard.pages.control.overview",
        "Batch state": "dashboard.pages.control.batch_state",
        "Watermark lag": "dashboard.pages.control.watermark_lag",
        "Watermark history": "dashboard.pages.control.watermark_history",
    },
    "Audit": {
        "dbt tests by run": "dashboard.pages.audit.dbt_tests",
        "Failing tests now": "dashboard.pages.audit.failing_tests",
        "Reconciliation": "dashboard.pages.audit.reconciliation",
        "Task durations": "dashboard.pages.audit.task_durations",
        "Recent errors": "dashboard.pages.audit.errors",
    },
    "Realtime": {
        "Stream health": "dashboard.pages.realtime.stream_health",
        "Throughput": "dashboard.pages.realtime.throughput",
        "Event quality": "dashboard.pages.realtime.event_quality",
        "Open alerts": "dashboard.pages.realtime.detention_alerts",
    },
    "Ask": {
        "Ask the pipeline": "dashboard.pages.ask.ask_pipeline",
    },
}

st.set_page_config(page_title=config.PAGE_TITLE, layout=config.LAYOUT)
style.inject_style()
register_template()

with st.sidebar:
    st.markdown(
        '<div class="fw-side-title">Fleet Warehouse</div>', unsafe_allow_html=True
    )
    st.markdown('<div class="fw-side-heading">Section</div>', unsafe_allow_html=True)
    section = st.radio(
        "Section", list(SECTIONS), label_visibility="collapsed", key="nav_section"
    )
    pages = SECTIONS[section]
    st.markdown('<div class="fw-side-divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="fw-side-heading">Page</div>', unsafe_allow_html=True)
    page_name = (
        st.selectbox("Page", list(pages), label_visibility="collapsed", key="nav_page")
        if pages
        else None
    )
    if config.demo_enabled():
        st.markdown(
            '<span class="fw-chip">Demo mode: bundled fixtures</span>',
            unsafe_allow_html=True,
        )

if page_name is None:
    layout.empty(f"The {section} section has no pages registered yet.")
else:
    st.session_state["_active_page_key"] = page_name.lower().replace(" ", "_")
    try:
        page = import_module(pages[page_name])
        if getattr(page, "STANDALONE", False):
            page.render()
        else:
            result = reader.read_view(page.VIEW)
            if result.ok:
                st.session_state["_active_page_read_at"] = result.read_at
                st.session_state["_active_page_reason"] = result.reason
                page.render(result.frame)
            else:
                layout.error_state(
                    result.error or "No data available.", reason=result.reason
                )
    except (ImportError, AttributeError) as exc:
        layout.error_state(f"{page_name} could not be loaded ({type(exc).__name__}).")
