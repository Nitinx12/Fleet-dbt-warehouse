"""Store sanitized per-delivery evidence for stream stage outcomes."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from psycopg2 import Error

from fleet_stream.job.db import insert_many

StageEvidence = tuple[str, str, datetime, str, int | None, int | None, str | None]
EVIDENCE_COLUMNS = (
    "event_id",
    "stage",
    "observed_at",
    "topic",
    "kafka_partition",
    "kafka_offset",
    "reason",
)


class EvidenceWriteError(RuntimeError):
    """Raised when a delivery outcome could not be recorded in Postgres."""


def record_evidence(rows: Sequence[StageEvidence]) -> None:
    """Write outcomes without storing event payloads."""
    try:
        insert_many(
            "audit.stream_delivery_evidence",
            EVIDENCE_COLUMNS,
            rows,
            ignore_conflicts=True,
        )
    except Error as error:
        raise EvidenceWriteError("could not write stream delivery evidence") from error
