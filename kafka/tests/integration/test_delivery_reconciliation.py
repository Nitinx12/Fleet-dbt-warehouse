"""Exercise the arrival sink and reconciliation SQL on disposable dev data."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest
from fleet_stream.job.arrivals import BACKFILL, UPSERT_WINNERS, record_arrivals
from fleet_stream.job.db import connection
from fleet_stream.monitor.reconcile import COMPARISON_SQL
from psycopg2 import sql

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_STREAM_RECON_INTEGRATION") != "1",
        reason="requires an isolated fleet_dev_stream_recon database",
    ),
]


def _event(event_id: str, **changes: Any) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "event_type": "ARRIVED",
        "stop_type": "DELIVERY",
        "facility_id": "RECON-FAC",
        "scheduled_datetime": "2000-01-01T23:50:00+00:00",
        "actual_datetime": "2000-01-02T00:10:00+00:00",
        "loaded_at": "2000-01-03T00:00:00+00:00",
        **changes,
    }


def test_late_duplicate_arrivals_and_symmetric_reconciliation() -> None:
    """Late arrivals reconcile by scheduled UTC date and duplicates retain evidence."""
    assert os.environ["PG_DBNAME"] == "fleet_dev_stream_recon"
    assert os.environ["PG_HOST"] in {"localhost", "127.0.0.1"}
    prefix = f"unit-{uuid4()}-"
    tie_low = _event(prefix + "match", facility_id="RECON-ALT")
    match = _event(prefix + "match")
    stream_only = _event(prefix + "stream-only")
    with connection() as conn, conn.cursor() as cursor:
        # An uncommitted transaction keeps the test out of the live replay.
        cursor.execute(
            "CREATE TEMP TABLE dim_facilities (facility_key bigint, facility_id text)"
        )
        cursor.execute("INSERT INTO dim_facilities VALUES (1, 'RECON-FAC')")
        cursor.execute("""
            CREATE TEMP TABLE fct_delivery_events (
                event_id text, facility_key bigint, event_type text,
                scheduled_datetime timestamp, actual_datetime timestamp
            )
        """)
        cursor.execute(
            """
            INSERT INTO fct_delivery_events VALUES
                (%s, 1, 'DELIVERY', '2000-01-01 23:50', '2000-01-02 00:10'),
                (%s, 1, 'DELIVERY', '2000-01-01 23:50', '2000-01-02 00:10'),
                (%s, 1, 'DELIVERY', NULL, '2000-01-02 00:10'),
                    (%s, 1, 'DELIVERY', now(), now()),
                    (%s, 1, 'DELIVERY', '2000-01-01 23:50', '2000-01-02 00:10')
        """,
            tuple(
                prefix + key
                for key in ("match", "gold-only", "invalid", "fresh", "queued")
            ),
        )
        cursor.execute(
            """
            INSERT INTO audit.stream_delivery_evidence (event_id, stage, observed_at)
            VALUES (%s, 'KAFKA_ACK', now())
        """,
            (prefix + "queued",),
        )
        cursor.execute(
            """
            INSERT INTO realtime.delivery_events_raw
            (event_id, event_type, stop_type, facility_id, scheduled_datetime,
             actual_datetime, event_time, detention_minutes, on_time_flag,
             location_city, location_state, loaded_at)
            VALUES (%s,'ARRIVED','DELIVERY','RECON-ALT',
                        '2000-01-03 00:00+00','2000-01-04 00:00+00','2000-01-04 00:00+00',
                        0,TRUE,'X','IL','2000-01-05 00:00+00')
        """,
            (prefix + "backfill",),
        )
        cursor.execute(BACKFILL)
        cursor.execute(
            UPSERT_WINNERS.format(scope="WHERE event_id = ANY(%s)"),
            ([prefix + "backfill"],),
        )
        cursor.execute(
            "SELECT scheduled_date FROM realtime.delivery_arrivals WHERE event_id = %s",
            (prefix + "backfill",),
        )
        assert cursor.fetchone() == (date(2000, 1, 3),)
        record_arrivals(cursor, [match, stream_only, match], datetime.now(UTC))
        record_arrivals(
            cursor,
            [tie_low, _event(prefix + "departed", event_type="DEPARTED")],
            datetime.now(UTC),
        )
        cursor.execute(
            """
            SELECT a.facility_id, a.scheduled_date, c.variants
            FROM realtime.delivery_arrivals a
            JOIN realtime.v_delivery_arrival_conflicts c USING (event_id)
            WHERE a.event_id = %s
        """,
            (prefix + "match",),
        )
        assert cursor.fetchone() == ("RECON-FAC", date(2000, 1, 1), 2)
        cursor.execute(
            "SELECT 1 FROM realtime.delivery_arrivals WHERE event_id = %s",
            (prefix + "departed",),
        )
        assert cursor.fetchone() is None
        cursor.execute(
            "SELECT control.start_batch('fleet_daily', 'fleet_daily_load', %s, now())",
            (prefix,),
        )
        batch_id = cursor.fetchone()[0]
        query = sql.SQL(COMPARISON_SQL.read_text(encoding="utf-8")).format(
            gold_schema=sql.Identifier("pg_temp")
        )
        cursor.execute(query, {"batch_id": batch_id, "age_hours": 24})
        cursor.execute(query, {"batch_id": batch_id, "age_hours": 24})
        assert cursor.rowcount == 0
        cursor.execute(
            """
            SELECT event_id, status, cause FROM audit.stream_delivery_results
            WHERE batch_id = %s AND event_id LIKE %s
        """,
            (batch_id, prefix + "%"),
        )
        assert {
            key.removeprefix(prefix): (status, cause)
            for key, status, cause in cursor.fetchall()
        } == {
            "backfill": ("MISSING_IN_GOLD", "UNKNOWN"),
            "gold-only": ("MISSING_IN_STREAM", "UNKNOWN"),
            "invalid": ("NOT_COMPARABLE", "INVALID_COMPARISON_KEY_OR_TIME"),
            "match": ("MATCH", "STREAM_VERSION_CONFLICT"),
            "stream-only": ("MISSING_IN_GOLD", "UNKNOWN"),
        }
        cursor.execute(
            """
            SELECT gold_count, stream_count, status FROM audit.v_stream_delivery_groups
            WHERE batch_id = %s AND facility_id = 'RECON-FAC' AND scheduled_date = '2000-01-01'
        """,
            (batch_id,),
        )
        assert cursor.fetchone() == (2, 2, "COUNT_DIFF")
        cursor.execute(
            "SELECT deferred_ids FROM audit.stream_delivery_checks WHERE batch_id = %s",
            (batch_id,),
        )
        assert cursor.fetchone() == (2,)
