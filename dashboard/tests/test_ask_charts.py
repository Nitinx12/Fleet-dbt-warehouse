"""Deterministic chart shape selection, formatting and safe table preparation."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

from dashboard.ask.charts import (
    ChartKind,
    ChartPlan,
    build_caption,
    choose_chart,
    display_frame,
    make_figure,
)


def test_empty_result_is_table() -> None:
    assert choose_chart(pd.DataFrame()).kind is ChartKind.TABLE
    assert choose_chart(pd.DataFrame(columns=["status", "n"])).kind is ChartKind.TABLE


def test_category_plus_numeric_is_bar() -> None:
    frame = pd.DataFrame({"status": ["FAILED", "SUCCEEDED"], "n": [2, 4]})
    assert choose_chart(frame) == ChartPlan(ChartKind.BAR, x="status", y="n")


def test_time_plus_numeric_is_line() -> None:
    frame = pd.DataFrame(
        {
            "day": pd.to_datetime(["2026-11-28", "2026-11-29"], utc=True),
            "n": [2, 4],
        }
    )
    assert choose_chart(frame) == ChartPlan(ChartKind.LINE, x="day", y="n")


def test_time_plus_numeric_wins_over_category() -> None:
    frame = pd.DataFrame(
        {
            "day": pd.to_datetime(["2026-11-28", "2026-11-29"], utc=True),
            "status": ["OK", "FAIL"],
            "n": [2, 4],
        }
    )
    plan = choose_chart(frame)
    assert plan.kind is ChartKind.LINE
    assert plan.x == "day"


def test_other_shapes_are_table() -> None:
    assert choose_chart(pd.DataFrame({"task_id": ["a", "b"]})).kind is ChartKind.TABLE
    assert choose_chart(pd.DataFrame({"n": [1, 2]})).kind is ChartKind.TABLE
    assert (
        choose_chart(pd.DataFrame({"n": [1, 2], "m": [3, 4]})).kind is ChartKind.TABLE
    )


def test_make_figure_uses_bar_and_line_only() -> None:
    bar = make_figure(
        pd.DataFrame({"status": ["OK", "FAIL"], "n": [1, 2]}),
        ChartPlan(ChartKind.BAR, x="status", y="n"),
    )
    line = make_figure(
        pd.DataFrame(
            {"day": pd.to_datetime(["2026-11-28", "2026-11-29"], utc=True), "n": [1, 2]}
        ),
        ChartPlan(ChartKind.LINE, x="day", y="n"),
    )
    assert bar is not None
    assert line is not None
    assert [trace.type for trace in bar.data] == ["bar"]
    assert [trace.type for trace in line.data] == ["scatter"]
    assert make_figure(pd.DataFrame(), ChartPlan(ChartKind.TABLE)) is None
    for trace in [*bar.data, *line.data]:
        assert trace.type not in {"pie", "donut", "gauge"}


def test_untrusted_category_text_is_not_html() -> None:
    frame = pd.DataFrame({"name": ["<script>alert(1)</script>"], "n": [1]})
    fig = make_figure(frame, ChartPlan(ChartKind.BAR, x="name", y="n"))
    assert fig is not None
    assert next(iter(fig.data[0].x)) == "<script>alert(1)</script>"


def test_caption_row_count_and_top_value() -> None:
    frame = pd.DataFrame({"task_id": ["a", "b"], "duration": [3, 9]})
    assert build_caption(frame) == "2 rows. Top value: duration = 9."
    assert build_caption(frame.iloc[0:0]) == "0 rows. No values returned."


def test_caption_category_top_value_is_literal_text() -> None:
    frame = pd.DataFrame({"task_id": ["<script>x</script>", "safe"]})
    caption = build_caption(frame)
    assert caption == "2 rows. Top value: task_id = <script>x</script>."


def test_caption_is_not_llm_summary() -> None:
    frame = pd.DataFrame({"n": [1]})
    assert build_caption(frame) == "1 row. Top value: n = 1."


def test_display_frame_formats_timestamps_in_ist() -> None:
    frame = pd.DataFrame(
        {"checked_at": pd.to_datetime(["2026-11-28T12:00:00Z"], utc=True)}
    )
    rendered = display_frame(frame)
    assert rendered.iloc[0, 0] == "2026-11-28 17:30 IST"


def test_display_frame_converts_untrusted_objects_to_safe_literals() -> None:
    frame = pd.DataFrame({"message": ["<img src=x onerror=alert(1)>"], "n": [1]})
    rendered = display_frame(frame)
    assert rendered.loc[0, "message"] == "<img src=x onerror=alert(1)>"
    assert rendered.loc[0, "n"] == 1


def test_read_at_formatting_is_not_mutation_of_query_result() -> None:
    checked_at = datetime(2026, 11, 28, 12, tzinfo=UTC)
    frame = pd.DataFrame({"checked_at": [checked_at]})
    _ = display_frame(frame)
    assert frame.loc[0, "checked_at"] == checked_at
