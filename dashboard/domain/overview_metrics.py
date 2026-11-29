"""Pure Overview metrics; missing inputs never become healthy defaults."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from dashboard import config
from dashboard.domain.status import age_seconds
from dashboard.domain.trust_score import ComponentScore, mart_trust_score


@dataclass(frozen=True)
class DurationPoint:
    label: str
    minutes: float | None
    status: str


@dataclass(frozen=True)
class OverviewMetrics:
    latest_status: str | None
    latest_at: datetime | None
    success_rate: float | None
    failed_batches: int | None
    dq_pass_rate: float | None
    dq_total: int | None
    recon_mismatches: int | None
    trust_score: int | None
    trust_status: str
    trust_detail: str
    components: tuple[ComponentScore, ...]


def classify_duration(status: object, duration_seconds: object) -> DurationPoint:
    """Separate measured durations from running or null ones."""
    text = str(status or "UNKNOWN").strip().upper()
    if text == "RUNNING":
        return DurationPoint("running", None, "running")
    try:
        value = float(duration_seconds)
    except (TypeError, ValueError):
        return DurationPoint("unavailable", None, "unavailable")
    if not pd.notna(value) or value < 0:
        return DurationPoint("unavailable", None, "unavailable")
    return DurationPoint("measured", value / 60, text)


def _numeric_sum(frame: pd.DataFrame, column: str) -> float | None:
    if column not in frame:
        return None
    values = pd.to_numeric(frame[column], errors="coerce").dropna()
    if values.empty:
        return None
    return float(values.sum())


def _latest_at(frame: pd.DataFrame) -> datetime | None:
    for column in ("finished_at", "started_at"):
        if column not in frame:
            continue
        values = pd.to_datetime(frame[column], utc=True, errors="coerce").dropna()
        if not values.empty:
            return values.max().to_pydatetime()
    return None


def _latest_status(frame: pd.DataFrame) -> str | None:
    if "status" not in frame or frame.empty:
        return None
    ordered = frame.copy()
    ordered["_ref"] = pd.to_datetime(
        ordered.get("finished_at", ordered.get("started_at")), utc=True, errors="coerce"
    )
    ordered = ordered.sort_values("_ref", ascending=False, na_position="last")
    return str(ordered.iloc[0]["status"]).upper()


def overview_metrics(
    frame: pd.DataFrame, *, now: datetime, recon_mismatches: int | None = None
) -> OverviewMetrics:
    """Compute Overview KPIs from real rows only."""
    if frame.empty:
        return OverviewMetrics(
            None, None, None, None, None, None, None, None, "unknown", "No data", ()
        )

    statuses = (
        frame["status"].astype(str).str.upper()
        if "status" in frame
        else pd.Series(dtype=str)
    )
    terminal = statuses.isin(["SUCCEEDED", "FAILED", "CANCELLED"])
    total = int(terminal.sum())
    succeeded = int(statuses.eq("SUCCEEDED").sum())
    failed = int(statuses.eq("FAILED").sum())

    dq_total_value = _numeric_sum(frame, "dq_checks_total")
    dq_failed_value = _numeric_sum(frame, "dq_checks_failed")
    dq_total = (
        int(dq_total_value)
        if dq_total_value is not None and dq_total_value > 0
        else None
    )
    pass_rate = None
    if dq_total is not None and dq_failed_value is not None and dq_failed_value >= 0:
        pass_rate = max(0.0, 100 * (1 - min(dq_failed_value, dq_total) / dq_total))

    if recon_mismatches is None:
        recon_value = _numeric_sum(frame, "recon_mismatches")
        recon_mismatches = int(recon_value) if recon_value is not None else None

    latest_at = _latest_at(frame)
    age = age_seconds(latest_at, now=now) if latest_at is not None else None
    trust = mart_trust_score(
        "overview",
        freshness_age_seconds=age,
        freshness_sla_seconds=config.BATCH_STALE_AFTER_SECONDS,
        dq_checks_total=dq_total,
        dq_checks_failed=int(dq_failed_value) if dq_failed_value is not None else None,
        recon_mismatch_count=recon_mismatches,
        recon_total=1 if recon_mismatches is not None else None,
    )
    available = sum(c.score is not None for c in trust.components)
    score = trust.score if available == 3 else None
    status = trust.status if available == 3 else "unknown"
    detail = (
        f"Partial: {available} of 3 inputs"
        if available < 3
        else "Freshness, tests and reconciliation"
    )
    return OverviewMetrics(
        latest_status=_latest_status(frame),
        latest_at=latest_at,
        success_rate=(100 * succeeded / total) if total else None,
        failed_batches=failed,
        dq_pass_rate=pass_rate,
        dq_total=dq_total,
        recon_mismatches=recon_mismatches,
        trust_score=score,
        trust_status=status,
        trust_detail=detail,
        components=trust.components,
    )
