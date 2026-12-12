"""Per-session question cap behavior."""

from __future__ import annotations

from dashboard.ask import limits


def test_default_question_cap_is_ten(monkeypatch) -> None:
    monkeypatch.delenv("ASK_QUESTION_CAP", raising=False)
    assert limits.question_cap() == 10


def test_question_cap_can_be_configured(monkeypatch) -> None:
    monkeypatch.setenv("ASK_QUESTION_CAP", "3")
    session: dict[str, object] = {}
    assert limits.question_cap() == 3
    assert limits.try_acquire_question(session)
    assert limits.try_acquire_question(session)
    assert limits.try_acquire_question(session)
    assert not limits.try_acquire_question(session)
    assert limits.questions_asked(session) == 3
    assert not limits.can_ask(session)
    assert limits.counter_text(session) == "Question 3 of 3 this session"


def test_invalid_configured_cap_uses_default(monkeypatch) -> None:
    monkeypatch.setenv("ASK_QUESTION_CAP", "0")
    assert limits.question_cap() == limits.QUESTION_CAP_DEFAULT
    monkeypatch.setenv("ASK_QUESTION_CAP", "nope")
    assert limits.question_cap() == limits.QUESTION_CAP_DEFAULT


def test_counter_text_shape(monkeypatch) -> None:
    monkeypatch.delenv("ASK_QUESTION_CAP", raising=False)
    session = {limits.QUESTION_COUNT_KEY: 3}
    assert limits.counter_text(session) == "Question 3 of 10 this session"
