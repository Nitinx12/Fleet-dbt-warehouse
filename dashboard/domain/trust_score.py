"""Trust scoring for batches and marts; pure and unit-tested.

Mart trust score (Phase 5): weighted components freshness, dbt/data-quality test
pass rate, and reconciliation within tolerance. Weights/thresholds come from
dashboard.config. Missing input makes a component N/A and never raises the score.
"""

from __future__ import annotations

from dataclasses import dataclass

from dashboard import config

_GRADES = ((90, "A"), (75, "B"), (60, "C"), (40, "D"), (0, "F"))


def _grade(score: int) -> str:
    for floor, letter in _GRADES:
        if score >= floor:
            return letter
    return "F"


def trust_score(
    batch_status: str,
    *,
    dq_checks_total: int | None = None,
    dq_checks_failed: int | None = None,
    age_seconds: float | None = None,
    stale_after_seconds: float | None = None,
) -> tuple[int, str]:
    """Return ``(0-100, letter)`` for a batch.

    Start at 100, cap by terminal status, then deduct for failed DQ checks
    (up to 60) and for a last run that is past its freshness SLA (up to 30).
    Unknown inputs simply do not deduct.
    """
    status = (batch_status or "").strip().upper()
    if status == "SUCCEEDED":
        score = 100
    elif status == "RUNNING":
        score = 70
    elif status == "CANCELLED":
        score = 50
    elif status == "FAILED":
        score = 40
    else:
        score = 20

    if dq_checks_total and dq_checks_failed and dq_checks_total > 0:
        score -= round(60 * min(dq_checks_failed, dq_checks_total) / dq_checks_total)

    if age_seconds is not None and stale_after_seconds:
        overdue = age_seconds - stale_after_seconds
        if overdue > 0:
            score -= round(30 * min(1.0, overdue / stale_after_seconds))

    score = max(0, min(100, score))
    return score, _grade(score)


@dataclass(frozen=True)
class ComponentScore:
    name: str
    status: str  # ok|warn|fail|unknown
    score: int | None
    detail: str


@dataclass(frozen=True)
class MartTrust:
    mart: str
    status: str
    score: int | None
    components: tuple[ComponentScore, ...]


def _status_from_score(score: int | None) -> str:
    if score is None:
        return "unknown"
    if score >= config.TRUST_WARN_SCORE:
        return "ok"
    if score >= config.TRUST_FAIL_SCORE:
        return "warn"
    return "fail"


def freshness_component(
    *, age_seconds: float | None, stale_after_seconds: float | None
) -> ComponentScore:
    if age_seconds is None or stale_after_seconds is None or stale_after_seconds <= 0:
        return ComponentScore("freshness", "unknown", None, "Missing freshness input")
    if age_seconds <= stale_after_seconds:
        score = 100
    else:
        overdue = age_seconds - stale_after_seconds
        score = max(0, 100 - round(100 * min(1.0, overdue / stale_after_seconds)))
    return ComponentScore(
        "freshness",
        _status_from_score(score),
        score,
        f"age={age_seconds:.0f}s sla={stale_after_seconds:.0f}s",
    )


def test_component(
    *, checks_total: int | None, checks_failed: int | None
) -> ComponentScore:
    if checks_total is None or checks_total <= 0 or checks_failed is None:
        return ComponentScore("tests", "unknown", None, "Missing test input")
    failed = max(0, min(checks_failed, checks_total))
    score = max(0, 100 - round(100 * failed / checks_total))
    return ComponentScore(
        "tests", _status_from_score(score), score, f"{failed}/{checks_total} failed"
    )


def reconciliation_component(
    *, mismatch_count: int | None, total: int | None = None
) -> ComponentScore:
    if mismatch_count is None:
        return ComponentScore(
            "reconciliation", "unknown", None, "Missing reconciliation input"
        )
    if total is not None and total <= 0:
        return ComponentScore(
            "reconciliation", "unknown", None, "No reconciliation targets"
        )
    if mismatch_count <= 0:
        return ComponentScore("reconciliation", "ok", 100, "Within tolerance")
    if total is None or total <= 0:
        score = 0
    else:
        score = max(0, 100 - round(100 * min(mismatch_count, total) / total))
    return ComponentScore(
        "reconciliation",
        _status_from_score(score),
        score,
        f"{mismatch_count} mismatch(es)",
    )


def mart_trust_score(
    mart: str,
    *,
    freshness_age_seconds: float | None = None,
    freshness_sla_seconds: float | None = None,
    dq_checks_total: int | None = None,
    dq_checks_failed: int | None = None,
    recon_mismatch_count: int | None = None,
    recon_total: int | None = None,
) -> MartTrust:
    """Compute mart trust score from available components; missing components are N/A."""
    components = (
        freshness_component(
            age_seconds=freshness_age_seconds, stale_after_seconds=freshness_sla_seconds
        ),
        test_component(checks_total=dq_checks_total, checks_failed=dq_checks_failed),
        reconciliation_component(
            mismatch_count=recon_mismatch_count, total=recon_total
        ),
    )
    weights = {
        "freshness": config.TRUST_WEIGHT_FRESHNESS,
        "tests": config.TRUST_WEIGHT_TESTS,
        "reconciliation": config.TRUST_WEIGHT_RECONCILIATION,
    }
    available = [(c, weights[c.name]) for c in components if c.score is not None]
    if not available:
        return MartTrust(mart, "unknown", None, components)
    total_weight = sum(w for _, w in available)
    score = round(
        sum(c.score * w for c, w in available if c.score is not None) / total_weight
    )
    statuses = [c.status for c in components]
    if "fail" in statuses:
        status = "fail"
    elif "warn" in statuses or (
        "unknown" in statuses and score >= config.TRUST_WARN_SCORE
    ):
        status = "warn"
    else:
        status = _status_from_score(score)
    return MartTrust(mart, status, score, components)
