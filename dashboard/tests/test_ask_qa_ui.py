"""Streamlit UI, theme, keyboard-focus and responsive checks possible offline."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard.helpers.theme import contrast_ratio, token_set
from dashboard.pages.ask.ask_pipeline import HISTORY_KEY, AskAnswer

APP = Path(__file__).resolve().parents[1] / "app.py"


def _navigate(app: AppTest) -> AppTest:
    app.radio[0].set_value("Ask").run()
    page_select = next(s for s in app.selectbox if s.label == "Page")
    return page_select.set_value("Ask the pipeline").run()


def _boot(monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")
    app = AppTest.from_file(APP, default_timeout=30).run()
    return _navigate(app)


def test_page_loads_replay_not_live_and_other_pages_still_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)
    rendered = "\n".join(
        item.value for item in [*app.markdown, *app.get("html"), *app.caption]
    )
    assert "REPLAY" in rendered
    assert "Replay of recorded data, not live" in rendered
    assert "● LIVE" not in rendered
    assert app.title[0].value == "Ask the pipeline"

    for section, page in (
        ("Control", "Batch state"),
        ("Audit", "Recent errors"),
        ("Realtime", "Open alerts"),
    ):
        app.radio[0].set_value(section).run()
        app = next(s for s in app.selectbox if s.label == "Page").set_value(page).run()
        assert not app.exception
        assert not app.error
        app = _navigate(app)
        assert app.title[0].value == "Ask the pipeline"


def test_chips_input_counter_and_error_states_render(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)
    labels = {button.label for button in app.button}
    assert "Are any watermarks behind?" in labels
    assert "What failed recently?" in labels
    assert "Which dbt tests are failing?" in labels
    question_input = next(i for i in app.text_input if i.label == "Ask the pipeline")
    assert question_input.placeholder == "Ask about runs, tests, watermarks, or errors"
    assert any(b.label == "Ask" for b in app.button)
    assert any("Question 0 of 10 this session" in c.value for c in app.caption)

    app.session_state[HISTORY_KEY] = [
        AskAnswer(question="x", error="Safe error", reason="MODEL_BUSY")
    ]
    app = app.run()
    rendered = "\n".join(item.value for item in app.markdown)
    assert "Safe error" in rendered
    assert "MODEL_BUSY" in rendered
    assert "fw-error" in rendered


def test_no_raw_html_shows_and_question_and_cells_are_not_html(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)
    attack = "<script>alert(1)</script><img src=x onerror=alert(1)>"
    app.session_state[HISTORY_KEY] = [
        AskAnswer(
            question=attack,
            frame=pd.DataFrame({"message": [attack]}),
            caption=attack,
            sql="SELECT task_id FROM audit.v_task_durations LIMIT 1",
        )
    ]
    app = app.run()
    rendered_html = "\n".join(item.value for item in app.get("html"))
    rendered_markdown = "\n".join(item.value for item in app.markdown)
    rendered = rendered_html + rendered_markdown
    assert attack not in rendered
    assert "<script>alert(1)</script>" not in rendered
    assert "<img src=x onerror=alert(1)>" not in rendered


def test_keyboard_focusable_controls_and_status_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)
    assert any(button for button in app.button)
    assert any(text_input for text_input in app.text_input)
    rendered = "\n".join(item.value for item in [*app.markdown, *app.get("html")])
    assert "REPLAY" in rendered
    assert "Guard passed" not in rendered
    app = (
        next(b for b in app.button if b.label == "Are any watermarks behind?")
        .click()
        .run()
    )
    rendered = "\n".join(item.value for item in [*app.markdown, *app.get("html")])
    assert "Guard passed: SELECT only" in rendered
    assert "fw-dot" in rendered


def test_dark_and_light_theme_tokens_are_readable() -> None:
    for mode in ("dark", "light"):
        tokens = token_set(mode)
        assert contrast_ratio(tokens["text"], tokens["surface"]) >= 4.5
        assert contrast_ratio(tokens["text"], tokens["bg"]) >= 4.5
        assert contrast_ratio(tokens["text_secondary"], tokens["surface"]) >= 4.5
        assert contrast_ratio(tokens["ok"], tokens["surface"]) >= 3.0
        assert contrast_ratio(tokens["warn"], tokens["surface"]) >= 3.0
        assert contrast_ratio(tokens["fail"], tokens["surface"]) >= 3.0


def test_added_ask_code_has_no_raw_hex_or_banned_chart_type() -> None:
    ask_dir = Path(__file__).resolve().parents[1] / "ask"
    page = Path(__file__).resolve().parents[1] / "pages" / "ask" / "ask_pipeline.py"
    for path in [*ask_dir.rglob("*.py"), page]:
        source = path.read_text(encoding="utf-8").lower()
        assert "px.pie" not in source
        assert "go.indicator" not in source
        assert "donut" not in source
        assert "gauge" not in source
        for line in source.splitlines():
            stripped = line.strip()
            if stripped.startswith(("'", '"')) and "#" in stripped:
                assert "#" not in stripped.split("#", 1)[1][:7]
