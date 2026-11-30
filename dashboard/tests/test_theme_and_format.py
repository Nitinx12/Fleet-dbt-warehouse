"""Theme tokens and format helpers."""

import pandas as pd

from dashboard.helpers.charts import enough_history
from dashboard.helpers.format import count, duration_seconds, format_age, pct
from dashboard.helpers.style import build_style
from dashboard.helpers.theme import (
    OKABE_ITO,
    STATUS,
    STATUS_LABELS,
    SURFACES,
    TOKENS,
    TYPE_SCALE,
    contrast_ratio,
    status_tints,
    status_word,
    token_set,
)


def test_theme_tokens_complete() -> None:
    for key in [
        "ok",
        "warn",
        "fail",
        "unknown",
        "info",
        "bronze",
        "silver",
        "gold",
        "control",
        "audit",
        "realtime",
    ]:
        assert key in TOKENS
    assert len(OKABE_ITO) == 8
    for key in ["ok", "warn", "fail", "unknown"]:
        assert key in STATUS_LABELS


def test_both_theme_token_sets_are_complete_and_legible() -> None:
    for mode, surfaces in SURFACES.items():
        tokens = token_set(mode)
        for key in surfaces:
            assert key in tokens
        for key in STATUS:
            assert key in tokens
            assert f"{key}_bg" in tokens
        assert contrast_ratio(surfaces["text"], surfaces["bg"]) >= 4.5
        assert contrast_ratio(surfaces["text"], surfaces["surface"]) >= 4.5
        assert contrast_ratio(surfaces["text_secondary"], surfaces["surface"]) >= 4.5
        assert contrast_ratio(surfaces["text_muted"], surfaces["surface_raised"]) >= 4.5
        for key in STATUS:
            assert contrast_ratio(tokens[key], surfaces["surface"]) >= 3.0
    assert len(status_tints()) == len(STATUS)


def test_style_is_one_block_with_self_hosted_fonts() -> None:
    css = build_style("dark")
    assert css.count("<style>") == 1
    assert css.count("</style>") == 1
    assert "data:font/woff2;base64," in css
    assert "font-family: Inter" in css
    assert 'font-family: "JetBrains Mono"' in css
    assert "--fw-kpi" in css or "--fw-space" in css
    assert "prefers-reduced-motion" in css
    assert ".fw-kpi" in css
    for selector in [
        ".fw-side-title",
        ".fw-purpose",
        ".fw-alert-warn",
        ".fw-filter-row",
        ".fw-section-head",
        ".fw-kpi-head",
        ".fw-kpi-flag",
        ".fw-kpi-progress-bar",
        ".fw-kpi-trend",
        ".fw-kpi-breakdown",
    ]:
        assert selector in css
    assert TYPE_SCALE["kpi_value"]["size"] == 32


def test_status_word_strips_the_glyph() -> None:
    assert status_word("ok") == "OK"
    assert status_word("unknown") == "N/A"
    assert status_word("custom") == "CUSTOM"


def test_format_helpers() -> None:
    assert duration_seconds(0) == "0s"
    assert duration_seconds(59) == "59s"
    assert duration_seconds(60) == "1m 0s"
    assert duration_seconds(3599) == "59m 59s"
    assert duration_seconds(3600) == "1h 0m"
    assert duration_seconds(86399) == "23h 59m"
    assert duration_seconds(86400) == "1 d 0 h"
    assert duration_seconds(None) == "–"
    assert duration_seconds(-1) == "–"
    assert duration_seconds(float("nan")) == "–"
    assert duration_seconds(3725) == "1h 2m"
    assert duration_seconds(65) == "1m 5s"
    assert count(12345) == "12,345"
    assert pct(12.345) == "12.3%"
    assert format_age(2) == "just now"
    assert format_age(12) == "12 s ago"
    assert format_age(180) == "3 min ago"
    assert format_age(7200) == "2 h ago"


def test_minimum_history_rule() -> None:
    short = pd.DataFrame({"value": [1, 2, None]})
    long = pd.DataFrame({"value": [1, 2, 3]})
    assert not enough_history(short, column="value")
    assert enough_history(long, column="value")
