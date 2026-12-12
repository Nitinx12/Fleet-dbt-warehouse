"""UTC boundary checks that distinguish UTC computation from IST display."""

from __future__ import annotations

import os
import shutil
import time
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from dashboard.ask.runner import run_query

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture(params=["UTC", "Asia/Kolkata"], ids=["utc", "asia_kolkata"])
def process_tz(request: pytest.FixtureRequest) -> str:
    """Run the test under a chosen process time zone and restore it."""
    original = os.environ.get("TZ")
    os.environ["TZ"] = request.param
    if hasattr(time, "tzset"):
        time.tzset()
    try:
        yield request.param
    finally:
        if original is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = original
        if hasattr(time, "tzset"):
            time.tzset()


def test_utc_day_boundary_day_truncation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_tz: str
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
