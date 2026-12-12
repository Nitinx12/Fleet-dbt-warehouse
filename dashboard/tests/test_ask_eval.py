"""Offline eval-harness checks: call budget, first-429 stop and failure detail."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from types import SimpleNamespace

import openai
import pandas as pd
import pytest

from dashboard.ask import eval as ask_eval
from dashboard.ask import llm, runner
from dashboard.ask.eval import DEFAULT_MAX_CALLS, run_eval

SAFE_SQL = "SELECT task_id FROM audit.v_task_durations LIMIT 10"
SECRET = "sk-test-secret-key-not-for-output"


def _http_response(status: int, headers: dict[str, str] | None = None) -> object:
    return SimpleNamespace(
        status_code=status,
        headers=headers or {},
        request=SimpleNamespace(headers={"Authorization": f"Bearer {SECRET}"}),
        history=[],
        next_request=None,
        text="",
    )


def _rate_limit(retry_after: str | None) -> openai.RateLimitError:
    headers = {"Retry-After": retry_after} if retry_after else {}
    return openai.RateLimitError(
        "rate limited", response=_http_response(429, headers), body=None
    )


def _completion(content: str) -> object:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class _Completions:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls: list[str] = []

    def create(self, *, model: str, messages: list[dict[str, str]]) -> object:
        self.calls.append(model)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class _Client:
    def __init__(self, outcomes: list[object]) -> None:
        self.completions = _Completions(outcomes)
        self.chat = SimpleNamespace(completions=self.completions)


def _question(question_id: str) -> ask_eval.GoldenQuestion:
    return ask_eval.GoldenQuestion(
        id=question_id,
        question=question_id,
        sql=SAFE_SQL,
        expect_columns=("task_id",),
        expect_row_count=1,
    )


def _result() -> runner.RunResult:
    frame = pd.DataFrame({"task_id": ["t1"]})
    return runner.RunResult(
        frame=frame,
        row_count=1,
        truncated=False,
        read_at=datetime.now(tz=UTC),
        sql=SAFE_SQL,
        views=("audit.v_task_durations",),
        applied_limit=10,
        demo=True,
    )


def test_budget_spends_on_retries_and_fallback_models() -> None:
    client = _Client(
        [_rate_limit("1"), _rate_limit("1"), _rate_limit("1"), _completion(SAFE_SQL)]
    )
    budget = llm.CallBudget(3)
    with pytest.raises(llm.CallBudgetExceeded):
        llm.generate_sql(
            "x",
            "schema",
            client=client,  # type: ignore[arg-type]
            models=["primary", "fallback"],
            sleeper=lambda _seconds: None,
            budget=budget,
        )
    assert client.completions.calls == ["primary", "primary", "primary"]
    assert budget.spent == 3


def test_budget_is_spent_before_any_provider_call() -> None:
    client = _Client([_completion(SAFE_SQL)])
    budget = llm.CallBudget(1)
    budget.spend()
    with pytest.raises(llm.CallBudgetExceeded):
        llm.generate_sql(
            "x",
            "schema",
            client=client,
            models=["m"],
            budget=budget,  # type: ignore[arg-type]
        )
    assert client.completions.calls == []


def test_stop_on_429_skips_retry_and_fallback() -> None:
    sleeps: list[float] = []
    client = _Client([_rate_limit("1"), _completion(SAFE_SQL)])
    with pytest.raises(llm.RateLimitedError) as exc_info:
        llm.generate_sql(
            "x",
            "schema",
            client=client,  # type: ignore[arg-type]
            models=["primary", "fallback"],
            sleeper=sleeps.append,
            stop_on_429=True,
        )
    assert isinstance(exc_info.value, llm.ModelBusyError)
    assert exc_info.value.reason_code == "RATE_LIMITED"
    assert exc_info.value.retry_after == 1.0
    assert client.completions.calls == ["primary"]
    assert sleeps == []


def test_run_eval_stops_at_first_429(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    attempted: list[str] = []

    def busy(question: str, schema: str, **kwargs: object) -> str:
        attempted.append(question)
        raise llm.RateLimitedError(retry_after=30.0)

    monkeypatch.setattr(
        ask_eval, "load_golden_questions", lambda: [_question("one"), _question("two")]
    )
    monkeypatch.setattr(ask_eval.llm, "generate_sql", busy)
    with caplog.at_level(logging.INFO):
        assert run_eval(max_calls=DEFAULT_MAX_CALLS) == 1
    assert attempted == ["one"]
    assert "one STOP RATE_LIMITED" in caplog.text
    assert SECRET not in caplog.text


def test_run_eval_stops_when_budget_is_spent(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    client = _Client([_completion(SAFE_SQL), _completion(SAFE_SQL)])
    monkeypatch.setattr(
        ask_eval,
        "load_golden_questions",
        lambda: [_question("one"), _question("two"), _question("three")],
    )
    monkeypatch.setattr(ask_eval.runner, "run_query", lambda _sql: _result())
    real_generate = llm.generate_sql

    def generate(question: str, schema: str, **kwargs: object) -> str:
        return real_generate(
            question,
            schema,
            client=client,
            models=["m"],
            **kwargs,  # type: ignore[arg-type]
        )

    monkeypatch.setattr(ask_eval.llm, "generate_sql", generate)
    with caplog.at_level(logging.INFO):
        assert run_eval(max_calls=2) == 1
    assert client.completions.calls == ["m", "m"]
    assert "STOP MODEL_CALL_BUDGET" in caplog.text
    assert "one PASS" in caplog.text
    assert "three" not in caplog.text
    assert SECRET not in caplog.text


def test_failed_check_logs_sql_and_expected_actual_columns(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    question = ask_eval.GoldenQuestion(
        id="shape",
        question="shape",
        sql=SAFE_SQL,
        expect_columns=("task_id", "status"),
        expect_row_count=1,
    )
    monkeypatch.setattr(ask_eval, "load_golden_questions", lambda: [question])
    monkeypatch.setattr(ask_eval.llm, "generate_sql", lambda *_a, **_k: SAFE_SQL)
    monkeypatch.setattr(ask_eval.runner, "run_query", lambda _sql: _result())
    with caplog.at_level(logging.INFO):
        assert run_eval(max_calls=DEFAULT_MAX_CALLS) == 1
    assert "shape FAIL COLUMNS" in caplog.text
    assert f"sql: {SAFE_SQL}" in caplog.text
    assert "expected columns: task_id, status" in caplog.text
    assert "actual columns: task_id" in caplog.text


def test_query_failure_logs_the_model_sql(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def reject(_sql: str) -> runner.RunResult:
        raise runner.QueryError("SUBQUERY_NOT_ALLOWED")

    monkeypatch.setattr(ask_eval, "load_golden_questions", lambda: [_question("shape")])
    monkeypatch.setattr(ask_eval.llm, "generate_sql", lambda *_a, **_k: SAFE_SQL)
    monkeypatch.setattr(ask_eval.runner, "run_query", reject)
    with caplog.at_level(logging.INFO):
        assert run_eval(max_calls=DEFAULT_MAX_CALLS) == 1
    assert "shape FAIL SUBQUERY_NOT_ALLOWED" in caplog.text
    assert f"sql: {SAFE_SQL}" in caplog.text


def test_main_uses_default_max_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, int] = {}
    monkeypatch.setattr(ask_eval, "run_eval", lambda **kwargs: seen.update(kwargs) or 0)
    assert ask_eval.main([]) == 0
    assert seen == {"max_calls": DEFAULT_MAX_CALLS}
    assert DEFAULT_MAX_CALLS == 20


def test_main_reads_max_calls_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, int] = {}
    monkeypatch.setattr(ask_eval, "run_eval", lambda **kwargs: seen.update(kwargs) or 0)
    assert ask_eval.main(["--max-calls", "3"]) == 0
    assert seen == {"max_calls": 3}


def test_main_rejects_non_positive_max_calls() -> None:
    with pytest.raises(SystemExit):
        ask_eval.main(["--max-calls", "0"])
