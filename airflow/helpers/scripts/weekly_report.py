"""Run the dbt weekly report for the prior completed local calendar week."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from .commads import ROOT, run_command

REPORT_TIMEZONE = "Asia/Kolkata"


def run_weekly_report(run_after: datetime) -> None:
    """Log the previous completed week for the supplied Airflow run time."""
    run_date = run_after.astimezone(ZoneInfo(REPORT_TIMEZONE)).date()
    week_end = run_date - timedelta(days=run_date.weekday())
    week_start = week_end - timedelta(weeks=1)
    project_dir = str(ROOT / "dbt")
    with TemporaryDirectory(prefix="fleet-weekly-report-") as artifacts:
        run_command(
            [
                "uv",
                "run",
                "--no-sync",
                "dbt",
                "run-operation",
                "weekly_fleet_report",
                "--project-dir",
                project_dir,
                "--profiles-dir",
                project_dir,
                "--target",
                os.getenv("DBT_TARGET", "dev"),
                "--target-path",
                artifacts,
                "--log-path",
                artifacts,
                "--args",
                json.dumps(
                    {
                        "week_start": week_start.isoformat(),
                        "week_end": week_end.isoformat(),
                    }
                ),
            ],
            timeout=240,
        )
