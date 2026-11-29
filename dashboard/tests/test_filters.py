"""Pure filter behavior on DataFrames."""

from __future__ import annotations

import pandas as pd

from dashboard.helpers.filters import apply_filters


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
