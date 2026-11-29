"""Charts stay nuanced: no pies, donuts or gauges anywhere in the dashboard."""

from __future__ import annotations

from pathlib import Path

from dashboard.helpers import charts

ROOT = Path(__file__).resolve().parents[1]


def test_banned_chart_kinds_are_absent() -> None:
    assert not hasattr(charts, "donut")
    assert not hasattr(charts, "gauge")
    assert not hasattr(charts, "treemap")
    sources = [ROOT / "helpers" / "charts.py", *(ROOT / "pages").rglob("*.py")]
    for path in sources:
        code = path.read_text(encoding="utf-8").lower()
        assert "px.pie" not in code
        assert "go.indicator" not in code
        assert "charts.donut" not in code
        assert "charts.gauge" not in code
        assert "charts.treemap" not in code


def test_history_gate_needs_three_points() -> None:
    import pandas as pd

    short = pd.DataFrame({"value": [1, 2, None]})
    long = pd.DataFrame({"value": [1, 2, 3]})
    assert not charts.enough_history(short, column="value")
    assert charts.enough_history(long, column="value")
