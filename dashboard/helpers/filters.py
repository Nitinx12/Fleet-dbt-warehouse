"""Sidebar filters applied to DataFrames after reads; pure and testable."""

from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

from dashboard.helpers.clock import now

TIME_PRESETS = {
    "Last 24 h": timedelta(hours=24),
    "7 d": timedelta(days=7),
    "30 d": timedelta(days=30),
    "90 d": timedelta(days=90),
    "All": None,
}

STATUS_OPTIONS = ["OK", "WARN", "FAIL", "N/A"]
LAYER_OPTIONS = ["bronze", "silver", "gold", "marts"]


def _qp_get(key: str, default: str = "") -> str:
    try:
        value = st.query_params.get(key, default)
    except (AttributeError, RuntimeError, KeyError, TypeError):
        return default
    if isinstance(value, list):
        return value[0] if value else default
    return str(value)


def _qp_get_all(key: str) -> list[str]:
    try:
        value = st.query_params.get_all(key)
    except (AttributeError, RuntimeError, KeyError, TypeError):
        try:
            value = st.query_params.get(key)
        except (AttributeError, RuntimeError, KeyError, TypeError):
            return []
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    return [str(value)]


def _qp_set(key: str, value: object) -> None:
    try:
        if value is None or value == "" or value == []:
            if key in st.query_params:
                del st.query_params[key]
            return
        st.query_params[key] = value
    except (AttributeError, RuntimeError, KeyError, TypeError):
        return


def sidebar_filters(frame: pd.DataFrame, *, page_key: str) -> dict[str, object]:
    """Render sidebar filters for columns present in ``frame`` and persist state."""
    cols = set(frame.columns)
    state: dict[str, object] = {}
    with st.sidebar:
        st.markdown('<div class="fw-side-divider"></div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="fw-side-heading">Filters</div>', unsafe_allow_html=True
        )
        if any(
            c in cols
            for c in (
                "logical_date",
                "started_at",
                "finished_at",
                "checked_at",
                "executed_at",
                "observed_at",
                "updated_at",
                "window_start",
            )
        ):
            preset_default = _qp_get(f"{page_key}_range", "7 d")
            options = list(TIME_PRESETS)
            if preset_default not in options:
                preset_default = "7 d"
            preset = st.selectbox(
                "Time range",
                options,
                index=options.index(preset_default),
                key=f"{page_key}_range",
            )
            _qp_set(f"{page_key}_range", preset)
            custom = None
            if preset == "All":
                state["time_delta"] = None
            else:
                state["time_delta"] = TIME_PRESETS[preset]
            if preset == "All":
                use_custom = st.checkbox(
                    "Custom date range",
                    value=bool(_qp_get(f"{page_key}_custom")),
                    key=f"{page_key}_custom_toggle",
                )
                _qp_set(f"{page_key}_custom", "1" if use_custom else "")
            else:
                use_custom = False
            if use_custom:
                custom = st.date_input(
                    "Custom range", value=(), key=f"{page_key}_custom_dates"
                )
                if isinstance(custom, tuple) and len(custom) == 2:
                    state["custom_range"] = custom
                else:
                    state["custom_range"] = None
            else:
                state["custom_range"] = None
        if "layer" in cols or "target_schema" in cols:
            default_layers = [
                v for v in _qp_get_all(f"{page_key}_layer") if v in LAYER_OPTIONS
            ]
            selected = st.multiselect(
                "Layer / schema",
                LAYER_OPTIONS,
                default=default_layers,
                key=f"{page_key}_layer_ms",
            )
            state["layers"] = selected
            _qp_set(f"{page_key}_layer", selected)
        status_col = (
            "status"
            if "status" in cols
            else ("batch_status" if "batch_status" in cols else None)
        )
        if status_col:
            default_status = [
                v for v in _qp_get_all(f"{page_key}_status") if v in STATUS_OPTIONS
            ] or list(STATUS_OPTIONS)
            selected = st.pills(
                "Status",
                STATUS_OPTIONS,
                selection_mode="multi",
                default=default_status,
                key=f"{page_key}_status_pills",
                width="stretch",
                help="Which batch states to keep",
            )
            state["statuses"] = list(selected or [])
            state["status_col"] = status_col
            _qp_set(f"{page_key}_status", state["statuses"])
        search_col = next(
            (
                c
                for c in (
                    "target_table",
                    "node_name",
                    "check_name",
                    "pipeline_name",
                    "stream_name",
                    "facility_id",
                    "task_id",
                )
                if c in cols
            ),
            None,
        )
        if search_col:
            default_search = _qp_get(f"{page_key}_q")
            q = st.text_input(
                "Model / table search", value=default_search, key=f"{page_key}_q_input"
            )
            state["search"] = q
            state["search_col"] = search_col
            _qp_set(f"{page_key}_q", q)
        if "severity" in cols:
            opts = sorted([str(v) for v in frame["severity"].dropna().unique()])
            default = [v for v in _qp_get_all(f"{page_key}_severity") if v in opts]
            selected = st.multiselect(
                "Severity", opts, default=default, key=f"{page_key}_severity_ms"
            )
            state["severities"] = selected
            _qp_set(f"{page_key}_severity", selected)
        if st.button(
            "Reset filters",
            key=f"{page_key}_reset",
            type="secondary",
            icon=":material/filter_alt_off:",
            help="Clear every filter for this page",
        ):
            for key in list(st.query_params.keys()):
                if key.startswith(f"{page_key}_"):
                    del st.query_params[key]
            for key in [
                f"{page_key}_range",
                f"{page_key}_custom_toggle",
                f"{page_key}_custom_dates",
                f"{page_key}_layer_ms",
                f"{page_key}_status_pills",
                f"{page_key}_q_input",
                f"{page_key}_severity_ms",
            ]:
                st.session_state.pop(key, None)
            st.rerun()
    return state


def _status_bucket(value: object) -> str:
    text = str(value or "").strip().upper()
    if text in {
        "SUCCEEDED",
        "SUCCESS",
        "PASS",
        "OK",
        "MATCH",
        "WITHIN_TOLERANCE",
        "RESOLVED",
    }:
        return "OK"
    if text in {"WARN", "WARNING", "SKIPPED", "CANCELLED", "RUNNING", "UP_FOR_RETRY"}:
        return "WARN"
    if text in {"FAILED", "FAIL", "ERROR", "MISMATCH", "OPEN", "CRITICAL"}:
        return "FAIL"
    return "N/A"


def _time_column(frame: pd.DataFrame) -> str | None:
    declared = frame.attrs.get("time_column")
    if isinstance(declared, str) and declared in frame.columns:
        return declared
    candidates = (
        "started_at",
        "finished_at",
        "checked_at",
        "observed_at",
        "occurred_at",
        "opened_at",
        "updated_at",
        "logical_date",
        "executed_at",
        "window_start",
        "batch_started_at",
        "invocation_started_at",
    )
    for col in candidates:
        if col in frame.columns:
            series = pd.to_datetime(frame[col], utc=True, errors="coerce")
            if series.notna().any():
                return col
    for col in candidates:
        if col in frame.columns:
            return col
    return None


def apply_filters(frame: pd.DataFrame, state: dict[str, object]) -> pd.DataFrame:
    """Apply sidebar filter state to ``frame``."""
    if frame.empty:
        return frame.copy()
    out = frame.copy()
    time_col = _time_column(out)
    if time_col and pd.api.types.is_datetime64_any_dtype(out[time_col]):
        delta = state.get("time_delta")
        custom = state.get("custom_range")
        series = pd.to_datetime(out[time_col], utc=True, errors="coerce")
        if isinstance(custom, tuple) and len(custom) == 2:
            start = pd.Timestamp(custom[0], tz="UTC")
            end = pd.Timestamp(custom[1], tz="UTC") + pd.Timedelta(days=1)
            out = out[(series >= start) & (series < end)]
        elif isinstance(delta, timedelta):
            cutoff = pd.Timestamp(now()) - pd.Timedelta(delta)
            out = out[(series >= cutoff) | series.isna()]
    layers = state.get("layers") or []
    if layers:
        layer_col = (
            "layer"
            if "layer" in out.columns
            else ("target_schema" if "target_schema" in out.columns else None)
        )
        if layer_col:
            out = out[out[layer_col].astype("string").isin([str(v) for v in layers])]
    statuses = state.get("statuses")
    status_col = state.get("status_col")
    if statuses and isinstance(status_col, str) and status_col in out.columns:
        buckets = {str(s) for s in statuses}
        out = out[out[status_col].map(_status_bucket).isin(buckets)]
    search = str(state.get("search") or "").strip().lower()
    search_col = state.get("search_col")
    if search and isinstance(search_col, str) and search_col in out.columns:
        out = out[
            out[search_col].astype("string").str.lower().str.contains(search, na=False)
        ]
    severities = state.get("severities") or []
    if severities and "severity" in out.columns:
        out = out[out["severity"].astype("string").isin([str(s) for s in severities])]
    return out


def previous_period(frame: pd.DataFrame, state: dict[str, object]) -> pd.DataFrame:
    """Rows in the window immediately before the active time filter."""
    delta = state.get("time_delta")
    if not isinstance(delta, timedelta) or frame.empty:
        return frame.iloc[0:0]
    base_state = dict(state)
    base_state["time_delta"] = None
    base_state["custom_range"] = None
    base = apply_filters(frame, base_state)
    time_col = _time_column(base)
    if time_col is None:
        return base.iloc[0:0]
    series = pd.to_datetime(base[time_col], utc=True, errors="coerce")
    end = pd.Timestamp(now()) - pd.Timedelta(delta)
    start = end - pd.Timedelta(delta)
    return base[(series >= start) & (series < end)]


def active_filter_summary(state: dict[str, object]) -> str:
    """Human-readable summary of active filters."""
    parts: list[str] = []
    delta = state.get("time_delta")
    custom = state.get("custom_range")
    if isinstance(custom, tuple) and len(custom) == 2:
        parts.append(f"{custom[0]} to {custom[1]}")
    elif isinstance(delta, timedelta):
        parts.append(
            next((k for k, v in TIME_PRESETS.items() if v == delta), "custom range")
        )
    elif "time_delta" in state:
        parts.append("All time")
    statuses = state.get("statuses")
    if statuses and set(statuses) != set(STATUS_OPTIONS):
        parts.append(", ".join(str(s) for s in statuses))
    layers = state.get("layers")
    if layers:
        parts.append("layer: " + ", ".join(str(layer) for layer in layers))
    search = str(state.get("search") or "").strip()
    if search:
        parts.append(f"search: {search}")
    severities = state.get("severities")
    if severities:
        parts.append("severity: " + ", ".join(str(sev) for sev in severities))
    return " · ".join(parts) if parts else "No filters applied"
