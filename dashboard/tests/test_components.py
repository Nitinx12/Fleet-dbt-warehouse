"""Component markup is safe and semantic; no Streamlit runtime needed."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from streamlit.testing.v1 import AppTest

from dashboard.components import kpi_card_html
from dashboard.domain.live import LiveState, StateInfo
from dashboard.helpers.components import (
    activity_feed_html,
    delta_html,
    empty_html,
    error_html,
    header_meta_html,
    section_head_html,
    stale_banner,
    state_pill_html,
)


def test_html_components_escape_data_values() -> None:
    attack = '<script>alert("x")</script>'
    assert attack not in state_pill_html("fail", attack)
    assert "&lt;script&gt;" in state_pill_html("fail", attack)
    assert attack not in kpi_card_html(attack, attack)
    assert "&lt;script&gt;" in kpi_card_html(attack, attack)
    assert attack not in error_html(attack, reason=attack)
    assert "&lt;script&gt;" in error_html(attack, reason=attack)
    rows = [{"time": "10:00 IST", "status": "fail", "message": attack}]
    assert attack not in activity_feed_html(rows)
    assert "&lt;script&gt;" in activity_feed_html(rows)


def test_state_pill_uses_text_and_color_token() -> None:
    markup = state_pill_html("live")
    assert "● LIVE" in markup
    assert "fw-live-dot" in markup
    assert "--fw-dot-color:" in markup
    assert state_pill_html("unknown", "N/A").endswith("</span>")


def test_delta_html_judges_direction_from_good_when() -> None:
    up_good = delta_html(80.0, 70.0, good_when="up", suffix="%")
    down_good = delta_html(70.0, 80.0, good_when="down", suffix="%")
    assert "fw-delta-good" in up_good
    assert "fw-delta-good" in down_good
    assert "▲" in up_good
    assert "▼" in down_good
    assert "fw-delta-bad" in delta_html(70.0, 80.0)
    assert "fw-delta-neutral" in delta_html(80.0, 80.0)
    assert delta_html(None, 80.0) == ""


def test_kpi_card_long_text_becomes_pill() -> None:
    markup = kpi_card_html("Long value", "Partial: 2 of 3 inputs", status="warn")
    assert '<span class="fw-chip">Partial: 2 of 3 inputs</span>' in markup
    assert "fw-kpi" in markup
    assert "empty_html" not in markup
    assert "Nothing needs attention" in empty_html("Nothing needs attention")


def test_kpi_card_markup_is_semantic() -> None:
    markup = kpi_card_html(
        "Trust score",
        88,
        "ok",
        sub="vs previous 7 d",
        delta="▲ 2.0",
        trend=[80, 84, 88],
        tooltip="Weighted score",
        icon="★",
        unit="/100",
        progress=88,
        progress_status="ok",
        breakdown="✔ freshness: 90/100",
    )
    assert "fw-kpi-ico" in markup
    assert 'aria-label="Status OK"' in markup
    assert 'aria-valuenow="88"' in markup
    assert '<img class="fw-kpi-trend" src="data:image/svg+xml' in markup
    assert '<details class="fw-kpi-breakdown">' in markup
    assert "/100" in markup


def test_kpi_card_key_marks_changed_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DASHBOARD_DEMO", raising=False)
    script = """
from dashboard.components import kpi_card, kpi_grid
with kpi_grid():
    kpi_card("Value", 1, key="change_probe")
    kpi_card("Value", 2, key="change_probe")
"""
    app = AppTest.from_string(script).run()

    assert not app.exception
    assert "fw-kpi-changed" in app.html[-1].value


def test_header_shows_data_as_of_and_stale_threshold() -> None:
    newest = datetime(2026, 11, 30, tzinfo=UTC)
    state = StateInfo(LiveState.STALE, "Stale data", 100000)
    markup = header_meta_html(
        state,
        next_refresh="Next refresh in 10 s",
        absolute="2026-11-30 12:00 IST",
        newest_at=newest,
    )

    assert "Data as of" in markup
    assert "Page refreshed just now" in markup
    assert "fw-alert-warn" in stale_banner(100000, 26 * 3600)
    assert "unavailable" in stale_banner(100000, None)


def test_section_head_escapes_hint() -> None:
    attack = '<script>alert("x")</script>'

    markup = section_head_html("Title", subtitle="Subtitle", info=attack)

    assert attack not in markup
    assert "&lt;script&gt;" in markup
    assert "fw-section-head" in markup
