"""Overview KPI correctness: no healthy defaults for missing inputs."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

from dashboard.domain.overview_metrics import classify_duration, overview_metrics

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


def _frame(**overrides: object) -> pd.DataFrame:
    row = {
        "status": "SUCCEEDED",
        "started_at": "2026-11-29T11:00:00+00:00",
        "finished_at": "2026-11-29T11:05:00+00:00",
        "duration_seconds": 300.0,
        "dq_checks_total": 10,
        "dq_checks_failed": 0,
        "recon_mismatches": 0,
    }
    row.update(overrides)
    return pd.DataFrame([row])


def test_all_missing_inputs_are_na_not_green() -> None:
    frame = _frame(
        status="RUNNING",
        finished_at=None,
        duration_seconds=None,
        dq_checks_total=0,
        dq_checks_failed=None,
        recon_mismatches=None,
    )
    metrics = overview_metrics(frame, now=NOW)
    assert metrics.trust_score is None
    assert metrics.trust_status == "unknown"
    assert metrics.dq_pass_rate is None
    assert metrics.recon_mismatches is None
    assert "Partial" in metrics.trust_detail


def test_empty_frame_has_no_healthy_defaults() -> None:
    metrics = overview_metrics(pd.DataFrame(), now=NOW)
    assert metrics.success_rate is None
    assert metrics.dq_pass_rate is None
    assert metrics.recon_mismatches is None
    assert metrics.trust_score is None


def test_real_zero_counts_are_zero_not_missing() -> None:
    metrics = overview_metrics(_frame(), now=NOW)
    assert metrics.dq_pass_rate == 100.0
    assert metrics.recon_mismatches == 0
    assert metrics.trust_score is not None
    assert metrics.trust_status != "unknown"


def test_failed_checks_reduce_pass_rate() -> None:
    metrics = overview_metrics(_frame(dq_checks_total=10, dq_checks_failed=2), now=NOW)
    assert metrics.dq_pass_rate == 80.0


def test_success_rate_excludes_running_runs() -> None:
    frame = pd.concat(
        [_frame(status="SUCCEEDED"), _frame(status="FAILED"), _frame(status="RUNNING")]
    )
    metrics = overview_metrics(frame, now=NOW)
    assert metrics.success_rate == 50.0


def test_reconciliation_override_uses_latest_target_count() -> None:
    metrics = overview_metrics(
        _frame(recon_mismatches=86_298), now=NOW, recon_mismatches=2
    )
    assert metrics.recon_mismatches == 2


def test_duration_classification_keeps_running_and_null_distinct() -> None:
    assert classify_duration("RUNNING", None).minutes is None
    assert classify_duration("RUNNING", None).label == "running"
    assert classify_duration("SUCCEEDED", None).label == "unavailable"
    assert classify_duration("FAILED", -5).minutes is None
    assert classify_duration("SUCCEEDED", 120).minutes == 2.0
