"""Record delivery-level reconciliation without blocking the governed batch."""

from __future__ import annotations

import os
from pathlib import Path

from psycopg2 import sql

from fleet_stream.contract import load_contract
from fleet_stream.job.db import connection, fetchone
from fleet_stream.monitor.lag import REGISTRATION
from fleet_stream.settings import StreamSettings

COMPARISON_SQL = Path(__file__).with_name("delivery_reconciliation.sql")
RAW_SEEDED = """
SELECT NOT EXISTS (
    SELECT 1
    FROM realtime.delivery_events_raw r
    WHERE r.event_type = 'ARRIVED' AND r.stop_type = 'DELIVERY'
        AND NOT EXISTS (
            SELECT 1 FROM realtime.delivery_arrival_observations o
            WHERE o.event_id = r.event_id AND o.facility_id = r.facility_id
                AND o.scheduled_at = r.scheduled_datetime AND o.arrived_at = r.actual_datetime
                AND o.loaded_at = r.loaded_at
        )
)
"""


def record_comparison(batch_id: int, age_hours: int) -> int:
    """Write one consistent comparison snapshot per warehouse batch."""
    gold_schema = "gold"
    if os.getenv("DBT_TARGET") == "ci":
        gold_schema = f"{os.getenv('DBT_SCHEMA_PREFIX', 'ci_')}_gold"
    query = sql.SQL(COMPARISON_SQL.read_text(encoding="utf-8")).format(
        gold_schema=sql.Identifier(gold_schema)
    )
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute(RAW_SEEDED)
        if not cursor.fetchone()[0]:
            raise RuntimeError(
                "retained raw arrivals have not been seeded by the stream job"
            )
        cursor.execute(query, {"batch_id": batch_id, "age_hours": age_hours})
        compared = cursor.rowcount
        conn.commit()
    return compared


def reconcile(
    batch_id: int,
    settings: StreamSettings,
    *,
    airflow_dag_id: str = "fleet_daily_load",
    airflow_run_id: str = "-",
) -> int:
    """Log an arrival comparison or explain why the stream was disabled."""
    from utils.audit import log_error

    contract = load_contract()
    registration = fetchone(REGISTRATION, (contract.stream,))
    if registration is None or registration[0] != "ENABLED":
        log_error(
            component="CONTROL",
            error_message=(
                "stream reconciliation skipped: no ENABLED stream "
                f"(run_id={airflow_run_id})"
            ),
            batch_id=batch_id,
            severity="WARNING",
            error_code="STREAM_SKIPPED",
            airflow_dag_id=airflow_dag_id,
            task_id="reconcile_stream",
        )
        return 0
    return record_comparison(batch_id, settings.min_window_age_hours)
