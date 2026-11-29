"""Theme tokens and format helpers."""

import pandas as pd

from dashboard.helpers.charts import enough_history
from dashboard.helpers.format import count, duration_seconds, format_age, pct
from dashboard.helpers.theme import OKABE_ITO, STATUS_LABELS, TOKENS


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


def test_format_helpers() -> None:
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
