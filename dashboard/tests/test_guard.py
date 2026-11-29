"""Contract guard: missing, extra and mistyped columns fail closed."""

import pandas as pd

from dashboard.data import guard, registry


def _matching_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "batch_id": pd.Series([1], dtype="int64"),
            "pipeline_name": ["fleet_daily"],
            "airflow_dag_id": ["fleet_daily_load"],
            "airflow_run_id": ["manual__1"],
            "logical_date": pd.to_datetime(["2026-11-29"], utc=True),
            "status": ["SUCCEEDED"],
            "attempt_number": pd.Series([1], dtype="int64"),
            "started_at": pd.to_datetime(["2026-11-29 02:00"], utc=True),
            "finished_at": pd.to_datetime(["2026-11-29 02:41"], utc=True),
            "duration_seconds": pd.Series([2472.0], dtype="float64"),
            "error_message": pd.Series([None], dtype="object"),
            "updated_at": pd.to_datetime(["2026-11-29 02:41"], utc=True),
        }
    )


def test_matching_frame_has_no_drift() -> None:
    spec = registry.spec_for("control.v_batch_current")
    assert guard.drift(spec.name, _matching_frame(), spec) == []


def test_missing_column_detected() -> None:
    spec = registry.spec_for("control.v_batch_current")
    frame = _matching_frame().drop(columns=["started_at"])
    assert any(
        "started_at: missing" in message
        for message in guard.drift(spec.name, frame, spec)
    )


def test_extra_column_detected() -> None:
    spec = registry.spec_for("control.v_batch_current")
    frame = _matching_frame().assign(secret_col=["x"])
    messages = guard.drift(spec.name, frame, spec)
    assert any("secret_col: not in contract" in message for message in messages)


def test_wrong_type_detected() -> None:
    spec = registry.spec_for("control.v_batch_current")
    frame = _matching_frame()
    frame["started_at"] = ["not a timestamp"]
    assert any(
        "is not timestamp" in message for message in guard.drift(spec.name, frame, spec)
    )


def test_empty_frame_reports_every_column() -> None:
    spec = registry.spec_for("control.v_batch_current")
    messages = guard.drift(spec.name, pd.DataFrame(), spec)
    assert len(messages) == len(spec.columns)
