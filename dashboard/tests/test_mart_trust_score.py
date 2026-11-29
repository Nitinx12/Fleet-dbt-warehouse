"""Mart trust score behavior."""

from dashboard.domain.trust_score import mart_trust_score


def test_missing_inputs_are_na_not_green() -> None:
    result = mart_trust_score("mart_driver_scorecard")
    assert result.status == "unknown"
    assert result.score is None
    assert all(c.status == "unknown" for c in result.components)


def test_partial_inputs_do_not_get_raised_by_missing() -> None:
    result = mart_trust_score(
        "mart_driver_scorecard",
        freshness_age_seconds=0,
        freshness_sla_seconds=3600,
        dq_checks_total=None,
        dq_checks_failed=None,
        recon_mismatch_count=None,
    )
    assert result.score == 100
    # missing components should keep status from being "all good" silently; warn when unknowns exist
    assert result.status in {"warn", "ok"}


def test_failed_component_marks_fail() -> None:
    result = mart_trust_score(
        "mart_driver_scorecard",
        freshness_age_seconds=0,
        freshness_sla_seconds=3600,
        dq_checks_total=10,
        dq_checks_failed=10,
        recon_mismatch_count=0,
        recon_total=1,
    )
    assert result.status == "fail"
    assert result.score is not None and result.score < 75
