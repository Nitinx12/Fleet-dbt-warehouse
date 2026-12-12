"""Pure filter behavior on DataFrames."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from dashboard.helpers import filters
from dashboard.helpers.filters import apply_filters, previous_period


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "logical_date": pd.to_datetime(
                ["2026-11-29T00:00:00Z", "2026-11-20T00:00:00Z"], utc=True
            ),
            "status": ["SUCCEEDED", "FAILED"],
            "layer": ["gold", "silver"],
            "target_table": ["mart_driver_scorecard", "stg_mysql__trips"],
            "severity": ["ERROR", "WARN"],
        }
    )


def test_apply_filters_status_and_layer() -> None:
    out = apply_filters(
        _frame(), {"statuses": ["FAIL"], "status_col": "status", "layers": ["silver"]}
    )
    assert len(out) == 1
    assert out.iloc[0]["target_table"] == "stg_mysql__trips"


def test_apply_filters_search() -> None:
    out = apply_filters(_frame(), {"search": "driver", "search_col": "target_table"})
    assert len(out) == 1
    assert out.iloc[0]["status"] == "SUCCEEDED"


def test_apply_filters_empty_returns_empty() -> None:
    out = apply_filters(_frame(), {"search": "missing", "search_col": "target_table"})
    assert out.empty


def test_time_filter_uses_contract_time_column_and_keeps_undated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(filters, "now", lambda: datetime(2026, 11, 30, tzinfo=UTC))
    frame = pd.DataFrame(
        {
            "logical_date": pd.to_datetime([None, None, None], utc=True),
            "started_at": pd.to_datetime(
                ["2026-11-28T12:00:00Z", "2026-11-15T12:00:00Z", None], utc=True
            ),
        }
    )
    frame.attrs["time_column"] = "started_at"
    out = apply_filters(frame, {"time_delta": pd.Timedelta(days=7)})
    assert len(out) == 2
    assert out["started_at"].isna().sum() == 1


def test_previous_period_returns_only_the_prior_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    current = datetime(2026, 11, 30, tzinfo=UTC)
    monkeypatch.setattr(filters, "now", lambda: current)
    frame = pd.DataFrame(
        {
            "started_at": pd.to_datetime(
                [
                    current - timedelta(hours=1),
                    current - timedelta(hours=25),
                    current - timedelta(hours=49),
                ],
                utc=True,
            ),
            "value": ["current", "previous", "older"],
        }
    )

    out = previous_period(frame, {"time_delta": timedelta(days=1)})

    assert out["value"].tolist() == ["previous"]
