"""UTC boundary checks that distinguish UTC computation from IST display."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from dashboard.ask.runner import run_query

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_utc_day_boundary_day_truncation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    poisoned_root = tmp_path / "fixtures"
    shutil.copytree(FIXTURES, poisoned_root)
    source = poisoned_root / "audit__v_task_durations.csv"
    columns = pd.read_csv(source, nrows=0).columns
    row = {column: "" for column in columns}
    row["started_at"] = "2026-11-28T18:45:00+00:00"
    row["status"] = "SUCCEEDED"
    row["batch_id"] = 1
    pd.DataFrame([row], columns=columns).to_csv(source, index=False)
    monkeypatch.setattr("dashboard.ask.runner._FIXTURES", poisoned_root)

    actual = run_query(
        "SELECT date_trunc('day', started_at) AS day, count(*) AS n "
        "FROM audit.v_task_durations GROUP BY date_trunc('day', started_at) LIMIT 10",
        demo=True,
    ).frame
    value = actual.iloc[0]["day"]
    actual_day = value.date() if isinstance(value, pd.Timestamp) else value
    assert actual_day == date(2026, 11, 28)
