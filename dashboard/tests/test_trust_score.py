"""Pure status and trust-score rules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from dashboard.domain import status
from dashboard.domain import trust_score as trust


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("SUCCEEDED", status.Status.OK),
        ("running", status.Status.OK),
        ("FAILED", status.Status.FAIL),
        ("CANCELLED", status.Status.WARN),
        ("unknown", status.Status.UNKNOWN),
        (None, status.Status.UNKNOWN),
    ],
)
def test_batch_status_mapping(value: str | None, expected: status.Status) -> None:
    assert status.batch_status(value) is expected


def test_freshness_sla_and_clock_skew() -> None:
    now = datetime(2026, 11, 29, tzinfo=UTC)
    recent = now - timedelta(minutes=30)
    old = now - timedelta(hours=30)

    assert (
        status.last_run_age(recent, now=now, stale_after_seconds=3600)
        is status.Status.OK
    )
    assert (
        status.last_run_age(old, now=now, stale_after_seconds=3600)
        is status.Status.STALE
    )
    assert (
        status.last_run_age(None, now=now, stale_after_seconds=3600)
        is status.Status.UNKNOWN
    )
    assert (
        status.last_run_age(
            now + timedelta(minutes=5), now=now, stale_after_seconds=3600
        )
        is status.Status.OK
    )


def test_age_seconds_is_never_negative() -> None:
    now = datetime(2026, 11, 29, tzinfo=UTC)

    assert status.age_seconds(None, now=now) is None
    assert status.age_seconds(now + timedelta(minutes=5), now=now) == 0.0
    assert status.age_seconds(now - timedelta(minutes=5), now=now) == 300.0


@pytest.mark.parametrize(
    ("value", "expected"),
    [("SUCCEEDED", 100), ("RUNNING", 70), ("CANCELLED", 50), ("FAILED", 40), ("", 20)],
)
def test_score_starts_from_terminal_status(value: str, expected: int) -> None:
    assert trust.trust_score(value)[0] == expected


def test_failed_data_quality_checks_deduct_up_to_sixty() -> None:
    assert (
        trust.trust_score("SUCCEEDED", dq_checks_total=10, dq_checks_failed=4)[0] == 76
    )
    assert (
        trust.trust_score("SUCCEEDED", dq_checks_total=10, dq_checks_failed=99)[0] == 40
    )
    assert (
        trust.trust_score("SUCCEEDED", dq_checks_total=None, dq_checks_failed=4)[0]
        == 100
    )


def test_stale_run_deducts_up_to_thirty() -> None:
    assert (
        trust.trust_score("SUCCEEDED", age_seconds=1500, stale_after_seconds=1000)[0]
        == 85
    )
    assert (
        trust.trust_score("SUCCEEDED", age_seconds=3000, stale_after_seconds=1000)[0]
        == 70
    )
    assert (
        trust.trust_score("SUCCEEDED", age_seconds=20, stale_after_seconds=None)[0]
        == 100
    )


def test_score_clamps_and_assigns_grade() -> None:
    score, grade = trust.trust_score(
        "FAILED",
        dq_checks_total=4,
        dq_checks_failed=4,
        age_seconds=10000,
        stale_after_seconds=1000,
    )
    assert (score, grade) == (0, "F")
    assert trust.trust_score("SUCCEEDED") == (100, "A")
    assert trust.trust_score("SUCCEEDED", dq_checks_total=10, dq_checks_failed=3) == (
        82,
        "B",
    )
