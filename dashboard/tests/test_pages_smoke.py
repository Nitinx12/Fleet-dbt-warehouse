"""Boot smoke: the shell renders pages in demo mode."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def _style_blocks(app: AppTest) -> list[str]:
    return [item.value for item in app.get("html") if "<style>" in item.value]


def test_app_boots_in_demo_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")

    app = AppTest.from_file(APP, default_timeout=30).run()

    assert not app.exception
    assert not app.error
    assert app.title[0].value == "Overview"
    marks = [m.value for m in app.markdown]
    assert any("REPLAY" in mark for mark in marks)
    assert not any("LIVE" in mark for mark in marks)
    page_select = next(s for s in app.selectbox if s.label == "Page")
    app = page_select.set_value("Batch state").run()
    assert not app.exception
    assert app.title[0].value == "Batch state"
    cards = [item.value for item in app.html if "fw-kpi-head" in item.value]
    assert len(cards) >= 4
    assert len(app.get("plotly_chart")) >= 1


def test_style_survives_interaction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert len(_style_blocks(app)) == 1
    app = (
        next(s for s in app.selectbox if s.label == "Page")
        .set_value("Batch state")
        .run()
    )
    assert len(_style_blocks(app)) == 1
    app = next(b for b in app.button if b.label == "Refresh now").click().run()
    assert len(_style_blocks(app)) == 1


def test_audit_section_renders_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")

    app = AppTest.from_file(APP, default_timeout=30).run()
    app.radio[0].set_value("Audit").run()

    assert not app.exception
    assert not app.error
    assert app.title[0].value


def test_realtime_section_renders_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")

    app = AppTest.from_file(APP, default_timeout=30).run()
    app.radio[0].set_value("Realtime").run()

    assert not app.exception
    assert not app.error
    assert app.title[0].value
    captions = [c.value for c in app.caption]
    assert any("Replay of recorded events, not live" in c for c in captions)
