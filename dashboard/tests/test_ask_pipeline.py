"""AppTest smoke for Ask the pipeline, safe errors and per-session cap."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from dashboard.ask import limits
from dashboard.pages.ask.ask_pipeline import HISTORY_KEY, AskAnswer

APP = Path(__file__).resolve().parents[1] / "app.py"


def _navigate(app: AppTest) -> AppTest:
    app.radio[0].set_value("Ask").run()
    page_select = next(s for s in app.selectbox if s.label == "Page")
    return page_select.set_value("Ask the pipeline").run()


def _boot(monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")
    monkeypatch.delenv("ASK_QUESTION_CAP", raising=False)
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert not app.exception
    assert not app.error
    return _navigate(app)


def test_ask_page_renders_header_input_chips_and_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)
    assert not app.exception
    assert not app.error
    assert app.title[0].value == "Ask the pipeline"

    markdown = [item.value for item in app.markdown]
    html = [item.value for item in app.get("html")]
    rendered = "\n".join(markdown + html + [c.value for c in app.caption])
    assert "REPLAY" in rendered
    assert "Replay of recorded data, not live" in rendered
    assert "Data as of" in rendered
    assert "IST" in rendered
    assert "Question 0 of 10 this session" in rendered
    assert "Answers can be wrong; check the shown SQL." in rendered

    text_input = next(i for i in app.text_input if i.label == "Ask the pipeline")
    assert text_input.placeholder == "Ask about runs, tests, watermarks, or errors"

    button_labels = {button.label for button in app.button}
    for _key, question, _filename in app_session_suggestions():
        assert question in button_labels
    for chip in (
        "Are any watermarks behind?",
        "What failed recently?",
        "Which dbt tests are failing?",
    ):
        assert chip in button_labels


def app_session_suggestions() -> list[tuple[str, str, str]]:
    from dashboard.pages.ask.ask_pipeline import _SUGGESTIONS

    return list(_SUGGESTIONS)


def test_recorded_chip_runs_guarded_sql_without_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)

    def no_llm(*args: object, **kwargs: object) -> str:
        raise AssertionError("recorded chip must not call the LLM")

    monkeypatch.setattr("dashboard.ask.llm.generate_sql", no_llm)
    chip = next(b for b in app.button if b.label == "Are any watermarks behind?")
    app = chip.click().run()

    assert not app.exception
    rendered = "\n".join(item.value for item in [*app.markdown, *app.get("html")])
    assert "Guard passed: SELECT only" in rendered
    assert "control.v_watermark_lag" in rendered
    assert "LIMIT 10" in rendered
    assert "Show SQL" in [expander.label for expander in app.expander]
    assert app.code
    assert "FROM control.v_watermark_lag" in app.code[0].value
    assert app.dataframe
    assert "Question 1 of 10 this session" in [c.value for c in app.caption]


def test_safe_error_state_with_reason_code_and_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)
    app.session_state[HISTORY_KEY] = [
        AskAnswer(
            question="<script>not html</script>",
            error="The model is busy. Try again later.",
            reason="MODEL_BUSY",
            retry_after=60,
        )
    ]
    app.session_state[limits.QUESTION_COUNT_KEY] = 1
    app = app.run()

    assert not app.exception
    rendered = "\n".join(item.value for item in app.markdown)
    assert "The model is busy. Try again later." in rendered
    assert "Retry after 60 s." in rendered
    assert "MODEL_BUSY" in rendered
    assert "fw-error" in rendered
    assert "<script>not html</script>" not in rendered
    st_text = [item.value for item in app.text_input]
    assert st_text is not None


def test_question_cap_blocks_and_shows_counter(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _boot(monkeypatch)
    app.session_state[limits.QUESTION_COUNT_KEY] = 10
    app = app.run()

    assert "Question 10 of 10 this session" in [c.value for c in app.caption]
    chip = next(b for b in app.button if b.label == "What failed recently?")
    app = chip.click().run()

    rendered = "\n".join(item.value for item in app.markdown)
    assert "Question cap reached for this session." in rendered
    assert "QUESTION_CAP" in rendered
    assert app.session_state[limits.QUESTION_COUNT_KEY] == 10


def test_model_busy_from_llm_is_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _boot(monkeypatch)

    def busy(*args: object, **kwargs: object) -> str:
        from dashboard.ask.llm import ModelBusyError

        raise ModelBusyError(retry_after=30)

    monkeypatch.setattr("dashboard.pages.ask.ask_pipeline.llm.generate_sql", busy)
    question = next(i for i in app.text_input if i.label == "Ask the pipeline")
    question.set_value("Which tasks were slowest in the last batch?")
    submit = next(b for b in app.button if b.label == "Ask")
    app = submit.click().run()

    rendered = "\n".join(item.value for item in app.markdown)
    assert "The model is busy. Try again later." in rendered
    assert "Retry after 30 s." in rendered
    assert "MODEL_BUSY" in rendered
    assert app.session_state[limits.QUESTION_COUNT_KEY] == 1


def test_too_long_question_reports_question_too_long(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dashboard.ask.llm import MAX_QUESTION_CHARS

    app = _boot(monkeypatch)
    question = next(i for i in app.text_input if i.label == "Ask the pipeline")
    question.set_value("x" * (MAX_QUESTION_CHARS + 1))
    submit = next(b for b in app.button if b.label == "Ask")
    app = submit.click().run()

    assert not app.exception
    rendered = "\n".join(item.value for item in app.markdown)
    assert "QUESTION_TOO_LONG" in rendered
    assert "The question is too long. Ask a shorter question." in rendered
    assert "The model is busy" not in rendered
    assert app.session_state[limits.QUESTION_COUNT_KEY] == 1
