"""Status badges with semantic tokens and text labels."""

from __future__ import annotations

import streamlit as st

from dashboard.domain.status import Status
from dashboard.helpers.theme import STATUS_LABELS, TOKENS

_BG = {
    "ok": "rgba(59,165,93,0.16)",
    "warn": "rgba(232,163,23,0.16)",
    "fail": "rgba(214,69,69,0.16)",
    "unknown": "rgba(138,148,166,0.16)",
    "stale": "rgba(232,163,23,0.16)",
    "running": "rgba(59,130,246,0.16)",
}


def _normalize(status: object) -> str:
    if isinstance(status, Status):
        return status.value
    text = str(status or "unknown").strip().lower()
    if text in {
        "succeeded",
        "success",
        "pass",
        "match",
        "within_tolerance",
        "resolved",
    }:
        return "ok"
    if text in {"warning", "skipped", "cancelled", "up_for_retry"}:
        return "warn"
    if text in {"failed", "error", "mismatch", "open", "critical"}:
        return "fail"
    if text in {"running"}:
        return "running"
    if text in {"stale"}:
        return "stale"
    return text if text in TOKENS else "unknown"


def status_badge(status: object, label: str | None = None) -> None:
    """Render a status badge; never rely on color alone."""
    key = _normalize(status)
    color = TOKENS.get(key, TOKENS["unknown"])
    bg = _BG.get(key, _BG["unknown"])
    text = label or STATUS_LABELS.get(key, f"– {key.upper()}")
    st.markdown(
        f'<span style="background:{bg};color:{color};padding:2px 10px;border-radius:12px;'
        f'font-size:0.8rem;font-weight:600;display:inline-block">{text}</span>',
        unsafe_allow_html=True,
    )


def badge(status: Status, label: str | None = None) -> None:
    """Backward-compatible badge."""
    status_badge(status, label=label)
