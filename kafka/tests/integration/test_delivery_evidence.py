"""Verify producer and Spark evidence against isolated dev Postgres."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fleet_stream.job.db import fetchall, fetchone
from fleet_stream.job.evidence import EvidenceWriteError, record_evidence

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_STREAM_RECON_INTEGRATION") != "1",
        reason="requires an isolated fleet_dev_stream_recon database",
    ),
]


def test_records_producer_and_spark_outcomes_in_postgres() -> None:
    """Use the real batched insert for Kafka acknowledgments and DLQ evidence."""
    assert os.getenv("PG_HOST") in {"localhost", "127.0.0.1"}
    assert fetchone("SELECT current_database()") == ("fleet_dev_stream_recon",)
    key = f"evidence-integration-{uuid4()}"
    topic = f"dev.recon_verify.test.{key}"
    timestamp = datetime.now(UTC)
    record_evidence(
        [
            (key, "KAFKA_ACK", timestamp, topic, 2, 14, None),
            (key, "PRODUCER_REJECTED", timestamp, f"{topic}.dlq", 1, 16, "contract"),
            (key, "SPARK_REJECTED", timestamp, topic, 2, 15, "invalid json"),
        ]
    )
    assert fetchall(
        """
        SELECT stage, observed_at, topic, kafka_partition, kafka_offset, reason
        FROM audit.stream_delivery_evidence WHERE event_id = %s ORDER BY evidence_id
        """,
        (key,),
    ) == [
        ("KAFKA_ACK", timestamp, topic, 2, 14, None),
        ("PRODUCER_REJECTED", timestamp, f"{topic}.dlq", 1, 16, "contract"),
        ("SPARK_REJECTED", timestamp, topic, 2, 15, "invalid json"),
    ]
    with pytest.raises(
        EvidenceWriteError, match="could not write stream delivery evidence"
    ):
        record_evidence([(key, "INVALID_STAGE", timestamp, topic, 2, 17, None)])
