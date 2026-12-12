"""Failure handling and recorded operation when the model is unavailable."""

from __future__ import annotations

from types import SimpleNamespace

import openai
import pytest

from dashboard.ask import llm
from dashboard.ask.sql_guard import UNANSWERABLE
from dashboard.pages.ask.ask_pipeline import _SUGGESTIONS, HISTORY_KEY

SAFE_SQL = "SELECT task_id FROM audit.v_task_durations LIMIT 10"


def completion(content: object) -> object:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def http_response(status: int, headers: dict[str, str] | None = None) -> object:
    return SimpleNamespace(
        status_code=status,
        headers=headers or {},
        request=SimpleNamespace(headers={}),
        history=[],
        next_request=None,
        text="",
    )


def rate_limit(retry_after: str | None = None) -> openai.RateLimitError:
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return openai.RateLimitError(
        "rate limited",
        response=http_response(429, headers),
        body=None,  # type: ignore[arg-type]
    )


def not_found() -> openai.NotFoundError:
    return openai.NotFoundError(
        "no longer available",
        response=http_response(404),
        body=None,  # type: ignore[arg-type]
    )


def server_error(status: int = 500) -> openai.APIStatusError:
    return openai.APIStatusError(
        "server error",
        response=http_response(status),
        body=None,  # type: ignore[arg-type]
    )


def timeout_error() -> openai.APITimeoutError:
    return openai.APITimeoutError(request=SimpleNamespace(headers={}))  # type: ignore[arg-type]


class FakeCompletions:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls: list[dict[str, object]] = []

    def create(self, *, model: str, messages: list[dict[str, str]]) -> object:
        self.calls.append({"model": model, "messages": messages})
        if not self.outcomes:
            raise AssertionError("unexpected extra model call")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes: list[object]) -> None:
        self.completions = FakeCompletions(outcomes)
        self.chat = SimpleNamespace(completions=self.completions)

    @property
    def calls(self) -> list[dict[str, object]]:
        return self.completions.calls


def test_pipeline_handling_short_429_then_success_not_model_quality() -> None:
    client = FakeClient([rate_limit("1"), completion(SAFE_SQL)])
    sleeps: list[float] = []
    result = llm.generate_sql(
        "x",
        "schema",
        client=client,
        models=["m"],
        sleeper=sleeps.append,  # type: ignore[arg-type]
    )
    assert result == SAFE_SQL
    assert len(client.calls) == 2
    assert sleeps == [1.0]


def test_pipeline_handling_short_429_retries_no_more_than_two() -> None:
    client = FakeClient(
        [rate_limit("1"), rate_limit("1"), rate_limit("1"), completion(SAFE_SQL)]
    )
    sleeps: list[float] = []
    result = llm.generate_sql(
        "x",
        "schema",
        client=client,
        models=["m", "f"],
        sleeper=sleeps.append,  # type: ignore[arg-type]
    )
    assert result == SAFE_SQL
    models = [call["model"] for call in client.calls]
    assert models[:3] == ["m", "m", "m"]
    assert len(sleeps) == 2


def test_pipeline_handling_long_429_moves_immediately_and_shows_wait() -> None:
    client = FakeClient([rate_limit("61"), completion(SAFE_SQL)])
    sleeps: list[float] = []
    result = llm.generate_sql(
        "x",
        "schema",
        client=client,  # type: ignore[arg-type]
        models=["primary", "fallback"],
        sleeper=sleeps.append,
    )
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == ["primary", "fallback"]
    assert sleeps == []

    failing = FakeClient([rate_limit("90"), rate_limit("120")])
    with pytest.raises(llm.ModelBusyError) as exc_info:
        llm.generate_sql(
            "x",
            "schema",
            client=failing,  # type: ignore[arg-type]
            models=["primary", "fallback"],
            sleeper=lambda _seconds: None,
        )
    assert exc_info.value.retry_after == 120
    assert str(exc_info.value) == "The model is busy. Try again later."


def test_pipeline_handling_retry_after_header_value_is_honored() -> None:
    client = FakeClient([rate_limit("60"), completion(SAFE_SQL)])
    sleeps: list[float] = []
    llm.generate_sql("x", "schema", client=client, models=["m"], sleeper=sleeps.append)  # type: ignore[arg-type]
    assert sleeps == [60.0]


def test_pipeline_handling_404_no_longer_available_falls_back() -> None:
    client = FakeClient([not_found(), completion(SAFE_SQL)])
    result = llm.generate_sql(
        "x",
        "schema",
        client=client,
        models=["old", "new"],  # type: ignore[arg-type]
    )
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == ["old", "new"]


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_pipeline_handling_5xx_falls_back(status: int) -> None:
    client = FakeClient([server_error(status), completion(SAFE_SQL)])
    result = llm.generate_sql("x", "schema", client=client, models=["a", "b"])  # type: ignore[arg-type]
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == ["a", "b"]


def test_pipeline_handling_timeout_falls_back_or_safe_error() -> None:
    client = FakeClient([timeout_error(), completion(SAFE_SQL)])
    result = llm.generate_sql("x", "schema", client=client, models=["a", "b"])  # type: ignore[arg-type]
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == ["a", "b"]

    failing = FakeClient([timeout_error(), timeout_error()])
    with pytest.raises(llm.ModelBusyError) as exc_info:
        llm.generate_sql("x", "schema", client=failing, models=["a", "b"])  # type: ignore[arg-type]
    assert str(exc_info.value) == "The model is busy. Try again later."


def test_pipeline_handling_all_models_failed_safe_message() -> None:
    client = FakeClient([not_found(), server_error(500), rate_limit("90")])
    with pytest.raises(llm.ModelBusyError) as exc_info:
        llm.generate_sql("x", "schema", client=client, models=["a", "b", "c"])  # type: ignore[arg-type]
    assert str(exc_info.value) == "The model is busy. Try again later."
    assert "Traceback" not in str(exc_info.value)


@pytest.mark.parametrize(
    "reply",
    [
        "",
        "   ",
        "garbage",
        "Here is the SQL:\nSELECT task_id FROM audit.v_task_durations LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations LIMIT 1 is your query",
        "The answer is SELECT task_id FROM audit.v_task_durations LIMIT 1",
        "```sql\nSELECT task_id FROM audit.v_task_durations LIMIT 1\n```",
        UNANSWERABLE,
    ],
)
def test_pipeline_handling_model_garbage_empty_prose_fence_unanswerable(
    reply: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dashboard.pages.ask.ask_pipeline import answer_question

    app_history: list[object] = []
    called = False

    def forbid_execution(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("invalid model output must not run")

    monkeypatch.setattr(llm, "generate_sql", lambda _q, _schema: reply)
    monkeypatch.setattr(
        "dashboard.pages.ask.ask_pipeline.llm.generate_sql",
        lambda _q, _schema: reply,
    )
    monkeypatch.setattr("dashboard.pages.ask.ask_pipeline._append", app_history.append)
    monkeypatch.setattr(
        "dashboard.pages.ask.ask_pipeline.limits.try_acquire_question",
        lambda _state: True,
    )
    monkeypatch.setattr("dashboard.ask.runner._run_duckdb", forbid_execution)
    monkeypatch.setattr("dashboard.ask.runner._run_postgres", forbid_execution)

    answer_question("x")
    assert app_history
    assert called is False


def test_pipeline_handling_sql_inside_code_fence_is_stripped_by_llm() -> None:
    client = FakeClient([completion(f"```sql\n{SAFE_SQL}\n```")])
    result = llm.generate_sql("x", "schema", client=client, models=["m"])  # type: ignore[arg-type]
    assert result == SAFE_SQL


def test_pipeline_handling_prose_with_sql_inside_is_rejected_by_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dashboard.ask.sql_guard import validate_sql

    checked = validate_sql(
        "Here is SQL: SELECT task_id FROM audit.v_task_durations LIMIT 1"
    )
    assert not checked.ok
    checked_fence = validate_sql(
        "```sql\nSELECT task_id FROM audit.v_task_durations LIMIT 1\n```"
    )
    assert not checked_fence.ok


def test_recorded_suggestion_chips_work_when_model_completely_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parents[1] / "app.py"
    monkeypatch.setenv("DASHBOARD_DEMO", "1")
    app = AppTest.from_file(app_path, default_timeout=30).run()
    app.radio[0].set_value("Ask").run()
    page_select = next(s for s in app.selectbox if s.label == "Page")
    app = page_select.set_value("Ask the pipeline").run()

    def model_down(*args: object, **kwargs: object) -> str:
        raise llm.ModelBusyError(retry_after=60)

    monkeypatch.setattr(llm, "generate_sql", model_down)
    monkeypatch.setattr("dashboard.pages.ask.ask_pipeline.llm.generate_sql", model_down)

    for chip_index, (_key, question, _filename) in enumerate(_SUGGESTIONS, start=1):
        chip = next(b for b in app.button if b.label == question)
        app = chip.click().run()
        assert not app.exception
        rendered = "\n".join(item.value for item in app.markdown)
        assert "Guard passed: SELECT only" in rendered
        assert app.session_state[HISTORY_KEY]
        assert app.session_state[HISTORY_KEY][-1].recorded is True
