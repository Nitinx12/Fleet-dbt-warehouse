"""Log a summary of the previous completed fleet reporting week."""

from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import DAG, get_current_context, task

AIRFLOW_DIRECTORY = Path(__file__).resolve().parents[1]
if str(AIRFLOW_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(AIRFLOW_DIRECTORY))

from helpers.scripts.weekly_report import REPORT_TIMEZONE, run_weekly_report


@task(task_id="report_weekly_fleet", retries=0, execution_timeout=timedelta(minutes=5))
def report_weekly_fleet() -> None:
    """Run the read-only weekly summary for the DAG run's reporting date."""
    run_weekly_report(get_current_context()["dag_run"].run_after)


with DAG(
    dag_id="fleet_report_weekly",
    description="Summarize loads, revenue, and delivery performance for the prior week.",
    schedule=os.getenv("FLEET_WEEKLY_REPORT_SCHEDULE", "0 9 * * 1"),
    start_date=pendulum.datetime(2025, 1, 1, tz=REPORT_TIMEZONE),
    catchup=False,
    max_active_runs=1,
    tags=["fleet", "weekly"],
    doc_md=(
        "# Fleet weekly report\n\n"
        "The task log summarizes the previous completed Monday–Sunday week in "
        "Asia/Kolkata using the sales and delivery marts."
    ),
    default_args={"owner": "fleet-data-eng"},
) as dag:
    report_weekly_fleet()
