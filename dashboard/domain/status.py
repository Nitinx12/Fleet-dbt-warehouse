"""Turn batch rows into dashboard statuses; pure functions, no Streamlit."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum


class Status(StrEnum):
    """Worst-case signal a panel can show."""

    OK = "ok"
    WARN = "warn"
    FAIL = "fail"
    STALE = "stale"
    UNKNOWN = "unknown"


def batch_status(status: str | None) -> Status:
    """Map a control.batch.status value onto a dashboard status."""
    match (status or "").strip().upper():
        case "SUCCEEDED":
            return Status.OK
        case "RUNNING":
            return Status.OK
        case "FAILED":
            return Status.FAIL
        case "CANCELLED":
            return Status.WARN
        case _:
            return Status.UNKNOWN


def last_run_age(
    finished_at: datetime | None,
    *,
    now: datetime,
    stale_after_seconds: float,
) -> Status:
    """OK while the last finish is inside the SLA, STALE once it is not."""
    if finished_at is None:
        return Status.UNKNOWN
    age = (now - finished_at).total_seconds()
    if age < 0:
        return Status.OK  # clock skew: never punish a future timestamp
    return Status.OK if age <= stale_after_seconds else Status.STALE


def age_seconds(finished_at: datetime | None, *, now: datetime) -> float | None:
    """Seconds since the last finish; None while a run is still open."""
    if finished_at is None:
        return None
    return max(0.0, (now - finished_at).total_seconds())
