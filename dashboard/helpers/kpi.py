"""KPI card helpers."""

from __future__ import annotations

import streamlit as st

from dashboard.helpers.theme import TOKENS


def kpi(label: str, value: str | float, *, hint: str | None = None, delta: str | None = None) -> None:
    st.metric(label, value, delta=delta, help=hint)


def card(label: str, value: str, *, status: str = "unknown", hint: str | None = None) -> None:
    color = TOKENS.get(status, TOKENS["unknown"])
    bg = f"{color}22"
    st.metric(label, value, help=hint)
    st.markdown(
        f"<div style='margin-top:-10px;margin-bottom:6px;height:4px;border-radius:4px;background:{color}'></div>",
        unsafe_allow_html=True,
    )
