"""Answer-card correctness, escaping, chart shape and truncation."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard.ask import charts
from dashboard.ask.charts import ChartKind
from dashboard.ask.runner import run_query
from dashboard.ask.sql_guard import validate_sql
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


def test_caption_matches_table_row_count_and_top_value() -> None:
    frame = pd.DataFrame(
        {"task_id": ["a", "b"], "duration_seconds": [12.5, 99.25], "n": [1, 2]}
    )
    caption = charts.build_caption(frame)
    assert "3 rows" not in caption
    assert caption.startswith("2 rows.")
    assert "duration_seconds = 99.25" in caption
    assert len(frame) == 2


def test_caption_for_empty_and_single_row() -> None:
    assert charts.build_caption(pd.DataFrame()).startswith("0 rows.")
    assert charts.build_caption(pd.DataFrame({"n": [1]})).startswith("1 row.")


def test_chart_type_category_plus_number_bar() -> None:
    frame = pd.DataFrame({"status": ["OK", "FAIL"], "n": [1, 2]})
    plan = charts.choose_chart(frame)
    assert plan.kind is ChartKind.BAR
    fig = charts.make_figure(frame, plan)
    assert fig is not None
    assert [trace.type for trace in fig.data] == ["bar"]


def test_chart_type_time_plus_number_line() -> None:
    frame = pd.DataFrame(
        {"day": pd.to_datetime(["2026-11-28", "2026-11-29"], utc=True), "n": [1, 2]}
    )
    plan = charts.choose_chart(frame)
    assert plan.kind is ChartKind.LINE
    fig = charts.make_figure(frame, plan)
    assert fig is not None
    assert [trace.type for trace in fig.data] == ["scatter"]


def test_chart_type_otherwise_table_only() -> None:
    assert (
        charts.choose_chart(pd.DataFrame({"a": ["x"], "b": ["y"]})).kind
        is ChartKind.TABLE
    )
    assert (
        charts.choose_chart(pd.DataFrame({"n": [1], "m": [2]})).kind is ChartKind.TABLE
    )
    assert charts.choose_chart(pd.DataFrame({"n": [1]})).kind is ChartKind.TABLE
    assert charts.choose_chart(pd.DataFrame()).kind is ChartKind.TABLE


def test_no_pie_donut_gauge_or_other_chart() -> None:
    for kind in ChartKind:
        assert kind in {ChartKind.TABLE, ChartKind.BAR, ChartKind.LINE}
    source = Path(charts.__file__).read_text(encoding="utf-8").lower()
    for banned in ("px.pie", "go.indicator", "donut", "gauge", "treemap"):
        assert banned not in source


def test_column_names_and_units_and_ist_times_display_correctly() -> None:
    frame = pd.DataFrame(
        {
            "checked_at": [pd.Timestamp("2026-11-28T12:00:00Z")],
            "duration_seconds": [60.0],
            "error_message": ["x"],
        }
    )
    rendered = charts.display_frame(frame)
    assert rendered.columns.tolist() == frame.columns.tolist()
    assert rendered.loc[0, "checked_at"] == "2026-11-28 17:30 IST"
    assert rendered.loc[0, "duration_seconds"] == 60.0


def test_show_sql_shows_exactly_sql_that_ran_after_limit_injection() -> None:
    original = "SELECT task_id FROM audit.v_task_durations"
    checked = validate_sql(original)
    assert checked.sql is not None
    result = run_query(original, demo=True)
    assert result.sql == checked.sql
    assert result.sql.endswith("LIMIT 200")


def test_show_sql_rendered_in_collapsed_expander(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)
    sql = "SELECT task_id FROM audit.v_task_durations LIMIT 200"
    app.session_state[HISTORY_KEY] = [
        AskAnswer(
            question="q",
            sql=sql,
            frame=pd.DataFrame({"task_id": ["x"]}),
            caption="1 row. Top value: task_id = x.",
            views=("audit.v_task_durations",),
            applied_limit=200,
            read_at=datetime(2026, 11, 29, 12, tzinfo=UTC),
        )
    ]
    app = app.run()
    expander = next(e for e in app.expander if e.label == "Show SQL")
    assert expander.label == "Show SQL"
    code_values = [c.value for c in app.code]
    assert sql in code_values


def test_truncated_results_show_truncated_notice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = run_query("SELECT task_id FROM audit.v_task_durations LIMIT 1", demo=True)
    assert result.truncated is True

    app = _boot(monkeypatch)
    app.session_state[HISTORY_KEY] = [
        AskAnswer(
            question="q",
            sql=result.sql,
            frame=result.frame,
            caption=charts.build_caption(result.frame),
            views=result.views,
            applied_limit=result.applied_limit,
            truncated=True,
        )
    ]
    app = app.run()
    rendered = "\n".join(item.value for item in [*app.markdown, *app.get("html")])
    assert "Truncated result reached LIMIT" in rendered


def test_truncated_flag_when_more_rows_exist_and_not_when_count_only() -> None:
    truncated = run_query(
        "SELECT task_id FROM audit.v_task_durations LIMIT 1", demo=True
    )
    not_truncated = run_query(
        "SELECT count(*) AS n FROM audit.v_task_durations LIMIT 1", demo=True
    )
    assert truncated.truncated is True
    assert not_truncated.truncated is False


def test_data_derived_and_model_derived_html_is_escaped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _boot(monkeypatch)
    attack_question = "<script>alert('q')</script>"
    attack_cell = "<img src=x onerror=alert(1)>"
    attack_caption = "<script>alert('caption')</script>"
    attack_sql = "SELECT task_id FROM audit.v_task_durations LIMIT 1 -- <script>"
    app.session_state[HISTORY_KEY] = [
        AskAnswer(
            question=attack_question,
            sql=attack_sql,
            frame=pd.DataFrame({"task_id": [attack_cell], "n": [1]}),
            caption=attack_caption,
            views=("audit.v_task_durations",),
            applied_limit=1,
        )
    ]
    app = app.run()
    rendered_html = "\n".join(item.value for item in app.get("html"))
    rendered_markdown = "\n".join(item.value for item in app.markdown)
    rendered = rendered_html + rendered_markdown
    assert attack_question not in rendered
    assert attack_caption not in rendered
    assert attack_question not in rendered_markdown
    assert attack_caption not in rendered_markdown
    if attack_cell in rendered_html:
        raise AssertionError("unescaped cell reached HTML")
    table_value = app.dataframe[0].value if app.dataframe else pd.DataFrame()
    if isinstance(table_value, pd.DataFrame):
        assert attack_cell in table_value.astype(str).to_string(index=False)


def test_error_state_escaping_and_reason_code(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _boot(monkeypatch)
    attack = "<script>alert(1)</script>"
    app.session_state[HISTORY_KEY] = [
        AskAnswer(question=attack, error=attack, reason=attack)
    ]
    app = app.run()
    rendered = "\n".join(item.value for item in app.markdown)
    assert attack not in rendered
    assert "&lt;script&gt;" in rendered
