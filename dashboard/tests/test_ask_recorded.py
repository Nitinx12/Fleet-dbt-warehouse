"""Recorded suggestion chips run the same guard and runner without an LLM."""

from __future__ import annotations

from pathlib import Path

from dashboard.ask.runner import run_query
from dashboard.ask.sql_guard import validate_sql
from dashboard.pages.ask.ask_pipeline import _SUGGESTIONS

_RECORDED = Path(__file__).resolve().parents[1] / "ask" / "recorded"


def test_three_suggestion_chips() -> None:
    assert len(_SUGGESTIONS) == 3
    labels = [question for _key, question, _filename in _SUGGESTIONS]
    assert "Are any watermarks behind?" in labels
    assert "What failed recently?" in labels
    assert "Which dbt tests are failing?" in labels


def test_recorded_sql_passes_guard_and_runs_in_demo() -> None:
    for _key, _question, filename in _SUGGESTIONS:
        sql = (_RECORDED / filename).read_text(encoding="utf-8")
        checked = validate_sql(sql)
        assert checked.ok, checked.reason
        assert checked.sql is not None
        result = run_query(sql, demo=True)
        assert result.sql == checked.sql
        assert result.row_count == len(result.frame)
        assert list(result.frame.columns)
