"""Offline golden questions with recorded SQL and measured fixture expectations."""

from __future__ import annotations

import pytest

from dashboard.ask.eval import check_result, load_golden_questions
from dashboard.ask.runner import run_query
from dashboard.ask.sql_guard import validate_sql


def test_at_least_fifteen_golden_questions() -> None:
    questions = load_golden_questions()
    assert len(questions) >= 15
    ids = [question.id for question in questions]
    assert len(ids) == len(set(ids))
    for question in questions:
        assert question.question.strip()
        checked = validate_sql(question.sql)
        assert checked.ok, (question.id, checked.reason)
        assert checked.sql is not None


@pytest.mark.parametrize(
    "question",
    load_golden_questions(),
    ids=lambda question: question.id,
)
def test_recorded_sql_matches_fixture_shape_and_values(question) -> None:
    result = run_query(question.sql, demo=True)
    mismatches = check_result(question, result)
    assert not mismatches, question.id


def test_golden_expectations_do_not_depend_on_live_model() -> None:
    questions = load_golden_questions()
    assert all(question.sql.strip() for question in questions)
    assert any(question.expect_value is not None for question in questions)
