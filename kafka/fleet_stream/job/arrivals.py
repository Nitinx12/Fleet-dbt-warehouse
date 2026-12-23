"""Store deterministic delivery arrivals and their distinct observed versions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from psycopg2.extras import execute_values

from fleet_stream.job.db import connection

INSERT_OBSERVATIONS = """
INSERT INTO realtime.delivery_arrival_observations (
    event_id, facility_id, scheduled_at, arrived_at, loaded_at, observed_at,
    topic, kafka_partition, kafka_offset, kafka_at, spark_at
) VALUES %s
ON CONFLICT DO NOTHING
"""

BACKFILL = """
INSERT INTO realtime.delivery_arrival_observations (
    event_id, facility_id, scheduled_at, arrived_at, loaded_at, observed_at
)
SELECT event_id, facility_id, scheduled_datetime, actual_datetime, loaded_at, updated_at
FROM realtime.delivery_events_raw
WHERE event_type = 'ARRIVED' AND stop_type = 'DELIVERY'
ON CONFLICT DO NOTHING
"""

UPSERT_WINNERS = """
INSERT INTO realtime.delivery_arrivals (event_id, facility_id, scheduled_at, arrived_at, loaded_at)
SELECT DISTINCT ON (event_id) event_id, facility_id, scheduled_at, arrived_at, loaded_at
FROM realtime.delivery_arrival_observations
{scope}
ORDER BY event_id, loaded_at DESC, facility_id COLLATE "C" DESC, scheduled_at DESC, arrived_at DESC
ON CONFLICT (event_id) DO UPDATE
SET facility_id = excluded.facility_id, scheduled_at = excluded.scheduled_at,
    arrived_at = excluded.arrived_at, loaded_at = excluded.loaded_at
WHERE (excluded.loaded_at, excluded.facility_id COLLATE "C", excluded.scheduled_at, excluded.arrived_at)
    > (delivery_arrivals.loaded_at, delivery_arrivals.facility_id COLLATE "C",
       delivery_arrivals.scheduled_at, delivery_arrivals.arrived_at)
"""


def record_arrivals(
    cursor: Any, rows: Sequence[Mapping[str, Any]], spark_at: datetime
) -> None:
    """Record validated arrivals in the same transaction as the raw sink."""
    arrivals = [
        (
            row["event_id"],
            row["facility_id"],
            row["scheduled_datetime"],
            row["actual_datetime"],
            row["loaded_at"],
            row.get("topic"),
            row.get("partition"),
            row.get("offset"),
            row.get("kafka_at"),
            spark_at,
        )
        for row in rows
        if row["event_type"] == "ARRIVED" and row["stop_type"] == "DELIVERY"
    ]
    if not arrivals:
        return
    execute_values(
        cursor,
        INSERT_OBSERVATIONS,
        arrivals,
        template="(%s,%s,%s,%s,%s,clock_timestamp(),%s,%s,%s,%s,%s)",
        page_size=1_000,
    )
    cursor.execute(
        UPSERT_WINNERS.format(scope="WHERE event_id = ANY(%s)"),
        (sorted({row[0] for row in arrivals}),),
    )


def backfill_arrivals() -> int:
    """Populate arrival facts from retained raw rows without replaying offsets."""
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute(BACKFILL)
        inserted = cursor.rowcount
        cursor.execute(UPSERT_WINNERS.format(scope=""))
        conn.commit()
    return inserted
