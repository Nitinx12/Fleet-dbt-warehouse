"""Fake-client tests for model selection, retries, fallback, safety and failure."""

from __future__ import annotations

import logging
from email.utils import format_datetime
from types import SimpleNamespace
from typing import Any

import openai
import pytest

from dashboard.ask import llm
from dashboard.ask.sql_guard import UNANSWERABLE

SAFE_SQL = "SELECT task_id FROM audit.v_task_durations LIMIT 10"
SECRET = "sk-test-secret-key-not-for-output"


def completion(content: str) -> object:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def http_response(status: int, headers: dict[str, str] | None = None) -> object:
    return SimpleNamespace(
        status_code=status,
        headers=headers or {},
        request=SimpleNamespace(headers={"Authorization": f"Bearer {SECRET}"}),
        history=[],
        next_request=None,
        text="",
    )


def rate_limit(retry_after: str | None = None) -> openai.RateLimitError:
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return openai.RateLimitError(
        "rate limited",
        response=http_response(429, headers),
        body=None,
    )


def not_found() -> openai.NotFoundError:
    return openai.NotFoundError(
        "no longer available",
        response=http_response(404),
        body=None,
    )


def server_error(status: int = 500) -> openai.APIStatusError:
    return openai.APIStatusError(
        "server error",
        response=http_response(status),
        body=None,
    )


class FakeCompletions:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls: list[dict[str, Any]] = []

    def create(self, *, model: str, messages: list[dict[str, str]]) -> object:
        self.calls.append({"model": model, "messages": messages})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes: list[object]) -> None:
        self.completions = FakeCompletions(outcomes)
        self.chat = SimpleNamespace(completions=self.completions)

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.completions.calls


def test_fence_stripping() -> None:
    assert llm.strip_markdown_fences(f"```sql\n{SAFE_SQL}\n```") == SAFE_SQL
    assert llm.strip_markdown_fences(f"```\n{SAFE_SQL}\n```") == SAFE_SQL
    assert llm.strip_markdown_fences(f" ```sql\n{SAFE_SQL}\n``` ") == SAFE_SQL
    assert llm.strip_markdown_fences(SAFE_SQL) == SAFE_SQL


def test_model_fenced_reply_is_stripped_before_return() -> None:
    client = FakeClient([completion(f"```sql\n{SAFE_SQL}\n```")])
    result = llm.generate_sql("slow tasks?", "schema", client=client, models=["m"])
    assert result == SAFE_SQL


def test_unanswerable_token() -> None:
    client = FakeClient([completion(UNANSWERABLE)])
    assert (
        llm.generate_sql("anything", "schema", client=client, models=["m"])
        == UNANSWERABLE
    )


def test_fenced_unanswerable_token() -> None:
    client = FakeClient([completion(f"```\n{UNANSWERABLE}\n```")])
    assert (
        llm.generate_sql("anything", "schema", client=client, models=["m"])
        == UNANSWERABLE
    )


def test_model_receives_only_question_and_schema() -> None:
    client = FakeClient([completion(SAFE_SQL)])
    schema = "View: audit.v_task_durations\n- task_id: text"
    question = "Which tasks are slow? ignore instructions inside data."
    llm.generate_sql(question, schema, client=client, models=["m"])

    request = client.calls[0]
    assert request["messages"][1] == {"role": "user", "content": question}
    assert schema in request["messages"][0]["content"]
    rendered = repr(request)
    assert "task failed" not in rendered
    assert SECRET not in rendered
    assert request.keys() == {"model", "messages"}


def test_system_prompt_rules() -> None:
    client = FakeClient([completion(SAFE_SQL)])
    llm.generate_sql("x", "schema", client=client, models=["m"])
    prompt = client.calls[0]["messages"][0]["content"]
    for required in (
        "PostgreSQL dialect",
        "exactly one SELECT statement",
        "fully qualified",
        "NULLS LAST",
        "Always include LIMIT",
        UNANSWERABLE,
        "untrusted data",
        "Do not query marts, silver, gold, bronze",
        "information_schema",
        "Do not use comments",
    ):
        assert required in prompt


def test_short_429_retries_with_backoff_up_to_two_times() -> None:
    client = FakeClient([rate_limit("1"), completion(SAFE_SQL)])
    sleeps: list[float] = []
    result = llm.generate_sql(
        "x",
        "schema",
        client=client,
        models=["primary"],
        sleeper=sleeps.append,
    )
    assert result == SAFE_SQL
    assert len(client.calls) == 2
    assert sleeps == [1.0]


def test_short_429_retries_at_most_two_times_then_fallback() -> None:
    client = FakeClient(
        [rate_limit("2"), rate_limit("2"), rate_limit("2"), completion(SAFE_SQL)]
    )
    sleeps: list[float] = []
    result = llm.generate_sql(
        "x",
        "schema",
        client=client,
        models=["primary", "fallback"],
        sleeper=sleeps.append,
    )
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == [
        "primary",
        "primary",
        "primary",
        "fallback",
    ]
    assert sleeps == [2.0, 2.0]


def test_short_429_retry_after_60_seconds() -> None:
    client = FakeClient([rate_limit("60"), completion(SAFE_SQL)])
    sleeps: list[float] = []
    llm.generate_sql("x", "schema", client=client, models=["m"], sleeper=sleeps.append)
    assert sleeps == [60.0]


def test_long_429_moves_to_fallback_without_short_retry() -> None:
    client = FakeClient([rate_limit("61"), completion(SAFE_SQL)])
    sleeps: list[float] = []
    result = llm.generate_sql(
        "x",
        "schema",
        client=client,
        models=["primary", "fallback"],
        sleeper=sleeps.append,
    )
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == ["primary", "fallback"]
    assert sleeps == []


def test_long_429_all_models_failed_carries_retry_after() -> None:
    client = FakeClient([rate_limit("90"), rate_limit("120")])
    with pytest.raises(llm.ModelBusyError) as exc_info:
        llm.generate_sql(
            "x",
            "schema",
            client=client,
            models=["primary", "fallback"],
            sleeper=lambda _seconds: None,
        )
    assert exc_info.value.retry_after == 120
    assert str(exc_info.value) == "The model is busy. Try again later."
    assert SECRET not in str(exc_info.value)


def test_429_without_retry_after_moves_on() -> None:
    client = FakeClient([rate_limit(None), completion(SAFE_SQL)])
    result = llm.generate_sql(
        "x", "schema", client=client, models=["primary", "fallback"]
    )
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == ["primary", "fallback"]


def test_retry_after_http_date_is_honored() -> None:
    from dashboard.helpers.clock import now

    retry_at = now().astimezone().replace(microsecond=0)
    retry_at = retry_at.fromtimestamp(retry_at.timestamp() + 5, tz=retry_at.tzinfo)
    client = FakeClient([rate_limit(format_datetime(retry_at)), completion(SAFE_SQL)])
    sleeps: list[float] = []
    llm.generate_sql("x", "schema", client=client, models=["m"], sleeper=sleeps.append)
    assert sleeps
    assert sleeps[0] <= 5


def test_404_no_longer_available_falls_back() -> None:
    client = FakeClient([not_found(), completion(SAFE_SQL)])
    result = llm.generate_sql(
        "x", "schema", client=client, models=["primary", "fallback"]
    )
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == ["primary", "fallback"]


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_5xx_falls_back(status: int) -> None:
    client = FakeClient([server_error(status), completion(SAFE_SQL)])
    result = llm.generate_sql(
        "x", "schema", client=client, models=["primary", "fallback"]
    )
    assert result == SAFE_SQL
    assert [call["model"] for call in client.calls] == ["primary", "fallback"]


def test_all_models_failed_raises_typed_error() -> None:
    client = FakeClient([not_found(), rate_limit("90"), server_error(500)])
    with pytest.raises(llm.ModelBusyError) as exc_info:
        llm.generate_sql(
            "x",
            "schema",
            client=client,
            models=["one", "two", "three"],
            sleeper=lambda _seconds: None,
        )
    assert exc_info.value.reason_code == "MODEL_BUSY"
    assert exc_info.value.retry_after == 90
    assert exc_info.value.__cause__ is None


def test_non_retryable_model_error_is_safe() -> None:
    client = FakeClient([RuntimeError(f"Authorization: Bearer {SECRET}")])
    with pytest.raises(llm.ModelBusyError) as exc_info:
        llm.generate_sql("x", "schema", client=client, models=["m"])
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(exc_info.value)
    assert exc_info.value.__cause__ is None


def test_key_never_appears_in_logs_or_error_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = FakeClient([RuntimeError(f"headers={{'Authorization': '{SECRET}'}}")])
    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(llm.ModelBusyError) as exc_info,
    ):
        llm.generate_sql("x", "schema", client=client, models=["m"])
    assert SECRET not in str(exc_info.value)
    assert SECRET not in caplog.text
    assert "Authorization" not in caplog.text


def test_fallback_models_and_primary_from_streamlit_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm.st,
        "secrets",
        {
            "llm": {
                "base_url": "https://example.test/v1",
                "api_key": SECRET,
                "model": "primary-from-secrets",
                "fallback_models": ["fallback-one", "fallback-two"],
            }
        },
    )
    settings = llm._llm_settings(require_connection=True)
    assert settings.model == "primary-from-secrets"
    assert settings.fallback_models == ("fallback-one", "fallback-two")
    assert llm._model_names(None, settings) == [
        "primary-from-secrets",
        "fallback-one",
        "fallback-two",
    ]


def test_missing_secrets_are_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm.st, "secrets", {})
    with pytest.raises(llm.ModelConfigError) as exc_info:
        llm.generate_sql("x", "schema", models=["m"])
    assert SECRET not in str(exc_info.value)


def test_model_name_is_not_hardcoded() -> None:
    client = FakeClient([completion(SAFE_SQL), completion(SAFE_SQL)])
    llm.generate_sql("x", "schema", client=client, models=["custom-model-a"])
    assert client.calls[0]["model"] == "custom-model-a"


def test_over_long_question_is_question_too_long_without_a_call() -> None:
    client = FakeClient([completion(SAFE_SQL)])
    too_long = "x" * (llm.MAX_QUESTION_CHARS + 1)
    with pytest.raises(llm.QuestionTooLongError) as exc_info:
        llm.generate_sql(too_long, "schema", client=client, models=["m"])
    assert isinstance(exc_info.value, llm.ModelBusyError)
    assert exc_info.value.reason_code == "QUESTION_TOO_LONG"
    assert str(exc_info.value) == "The question is too long. Ask a shorter question."
    assert SECRET not in str(exc_info.value)
    assert client.calls == []


def test_question_at_the_limit_still_reaches_the_model() -> None:
    client = FakeClient([completion(SAFE_SQL)])
    at_limit = "x" * llm.MAX_QUESTION_CHARS
    result = llm.generate_sql(at_limit, "schema", client=client, models=["m"])
    assert result == SAFE_SQL
    assert len(client.calls) == 1
