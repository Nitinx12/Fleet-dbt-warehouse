"""Component markup is safe and semantic; no Streamlit runtime needed."""

from __future__ import annotations

from dashboard.helpers.components import (
    activity_feed_html,
    delta_html,
    empty_html,
    error_html,
    kpi_card_html,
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
