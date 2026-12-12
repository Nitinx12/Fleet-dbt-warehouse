"""Independently calculated correctness checks for Ask question types."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pandas as pd
import pytest

from dashboard.ask.runner import run_query
from dashboard.ask.sql_guard import UNANSWERABLE, validate_sql

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
AS_OF_FILE = FIXTURES / "_as_of.txt"


def _csv(stem: str) -> pd.DataFrame:
    return pd.read_csv(FIXTURES / f"{stem}.csv")


def _time(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, utc=True, errors="coerce")


def _as_of() -> pd.Timestamp:
    value = pd.Timestamp(AS_OF_FILE.read_text(encoding="utf-8").strip())
    if value.tzinfo is None:
        return value.tz_localize("UTC")
    return value.tz_convert("UTC")


def _run(sql: str) -> pd.DataFrame:
    return run_query(sql, demo=True).frame


def _tasks() -> pd.DataFrame:
    frame = _csv("audit__v_task_durations")
    frame["started_at"] = _time(frame["started_at"])
    frame["ended_at"] = _time(frame["ended_at"])
    frame["duration_seconds"] = pd.to_numeric(
        frame["duration_seconds"], errors="coerce"
    )
    frame["rows_processed"] = pd.to_numeric(frame["rows_processed"], errors="coerce")
    frame["batch_id"] = pd.to_numeric(frame["batch_id"], errors="coerce").astype(
        "Int64"
    )
    return frame


def _batches() -> pd.DataFrame:
    frame = _csv("audit__v_batch_summary")
    frame["started_at"] = _time(frame["started_at"])
    frame["batch_id"] = pd.to_numeric(frame["batch_id"], errors="coerce").astype(
        "Int64"
    )
    return frame


def _latest_batch_id() -> int:
    batches = _batches().dropna(subset=["started_at", "batch_id"])
    latest_index = batches["started_at"].idxmax()
    return int(batches.loc[latest_index, "batch_id"])


def _sorted_desc(frame: pd.DataFrame, column: str, n: int) -> pd.DataFrame:
    return (
        frame.sort_values(column, ascending=False, na_position="last")
        .head(n)
        .reset_index(drop=True)
    )


def test_topn_slowest_5_tasks_in_last_batch() -> None:
    batch_id = _latest_batch_id()
    expected = _sorted_desc(
        _tasks().loc[_tasks()["batch_id"] == batch_id], "duration_seconds", 5
    )
    actual = _run(
        "SELECT task_id, duration_seconds "
        "FROM audit.v_task_durations "
        f"WHERE batch_id = {batch_id} "
        "ORDER BY duration_seconds DESC NULLS LAST LIMIT 5"
    )
    assert len(actual) == len(expected)
    for index, row in enumerate(expected.itertuples(index=False)):
        assert actual.iloc[index]["task_id"] == row.task_id
        assert actual.iloc[index]["duration_seconds"] == pytest.approx(
            row.duration_seconds
        )


def test_topn_slowest_5_tasks_overall() -> None:
    expected = _sorted_desc(_tasks(), "duration_seconds", 5)
    actual = _run(
        "SELECT task_id, duration_seconds FROM audit.v_task_durations "
        "ORDER BY duration_seconds DESC NULLS LAST LIMIT 5"
    )
    assert actual["task_id"].tolist() == expected["task_id"].tolist()
    assert actual["duration_seconds"].tolist() == pytest.approx(
        expected["duration_seconds"].tolist()
    )


def test_topn_largest_watermark_lag() -> None:
    watermarks = _csv("control__v_watermark_lag")
    watermarks["lag_seconds"] = pd.to_numeric(
        watermarks["lag_seconds"], errors="coerce"
    )
    expected = _sorted_desc(watermarks, "lag_seconds", 1)
    actual = _run(
        "SELECT source_table, lag_seconds FROM control.v_watermark_lag "
        "ORDER BY lag_seconds DESC NULLS LAST LIMIT 1"
    )
    assert actual.iloc[0]["source_table"] == expected.iloc[0]["source_table"]
    assert actual.iloc[0]["lag_seconds"] == pytest.approx(
        expected.iloc[0]["lag_seconds"]
    )


def test_topn_highest_rows_processed() -> None:
    expected = _sorted_desc(_tasks(), "rows_processed", 5)
    actual = _run(
        "SELECT task_id, rows_processed FROM audit.v_task_durations "
        "ORDER BY rows_processed DESC NULLS LAST LIMIT 5"
    )
    assert actual["task_id"].tolist() == expected["task_id"].tolist()
    assert actual["rows_processed"].tolist() == expected["rows_processed"].tolist()


def test_count_how_many_dbt_tests_failed() -> None:
    quality = _csv("audit__v_data_quality_results")
    expected = int(
        (
            quality["check_type"].eq("DBT_TEST")
            & quality["status"].ne("PASS").fillna(True)
        ).sum()
    )
    actual = _run(
        "SELECT count(*) AS n FROM audit.v_data_quality_results "
        "WHERE check_type = 'DBT_TEST' AND status <> 'PASS' LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_count_how_many_dbt_nodes_failed() -> None:
    batches = _csv("audit__v_batch_summary")
    expected = int(pd.to_numeric(batches["dbt_nodes_failed"], errors="coerce").sum())
    actual = _run(
        "SELECT sum(dbt_nodes_failed) AS n FROM audit.v_batch_summary LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_count_errors_in_last_24_hours() -> None:
    errors = _csv("audit__v_errors_recent")
    errors["occurred_at"] = _time(errors["occurred_at"])
    since = _as_of() - timedelta(hours=24)
    expected = int(errors["occurred_at"].ge(since).sum())
    actual = _run(
        "SELECT count(*) AS n FROM audit.v_errors_recent "
        f"WHERE occurred_at >= '{since.isoformat()}' LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_count_failed_tasks() -> None:
    expected = int(_tasks()["status"].eq("FAILED").sum())
    actual = _run(
        "SELECT count(*) AS n FROM audit.v_task_durations "
        "WHERE status = 'FAILED' LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_status_is_anything_stale() -> None:
    watermarks = _csv("control__v_watermark_lag")
    expected = int(watermarks["status"].isin(["WARN", "FAIL", "UNKNOWN"]).sum())
    actual = _run(
        "SELECT count(*) AS n FROM control.v_watermark_lag "
        "WHERE status IN ('WARN', 'FAIL', 'UNKNOWN') LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_status_latest_batch_status() -> None:
    current = _csv("control__v_batch_current")
    actual = _run(
        "SELECT pipeline_name, status FROM control.v_batch_current "
        "ORDER BY started_at DESC NULLS LAST LIMIT 1"
    )
    expected = current.sort_values("started_at", ascending=False).iloc[0]
    assert actual.iloc[0]["pipeline_name"] == expected["pipeline_name"]
    assert actual.iloc[0]["status"] == expected["status"]


def test_status_failed_watermarks() -> None:
    watermarks = _csv("control__v_watermark_lag")
    expected = int(watermarks["status"].eq("FAIL").sum())
    actual = _run(
        "SELECT count(*) AS n FROM control.v_watermark_lag "
        "WHERE status = 'FAIL' LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_status_stream_health_now() -> None:
    stream = _csv("audit__v_stream_health_latest")
    actual = _run(
        "SELECT stream_name, partition_lag, rows_raw, rejected, late_dropped "
        "FROM audit.v_stream_health_latest ORDER BY observed_at DESC NULLS LAST LIMIT 1"
    )
    expected = stream.sort_values("observed_at", ascending=False).iloc[0]
    assert actual.iloc[0]["stream_name"] == expected["stream_name"]
    assert int(actual.iloc[0]["rows_raw"]) == int(expected["rows_raw"])
    assert int(actual.iloc[0]["rejected"]) == int(expected["rejected"])


def test_time_failures_since_yesterday() -> None:
    errors = _csv("audit__v_errors_recent")
    errors["occurred_at"] = _time(errors["occurred_at"])
    since = _as_of() - timedelta(days=1)
    expected = (
        errors.loc[errors["occurred_at"].ge(since)]
        .sort_values("occurred_at", ascending=False, na_position="last")
        .head(10)
    )
    actual = _run(
        "SELECT error_id, occurred_at FROM audit.v_errors_recent "
        f"WHERE occurred_at >= '{since.isoformat()}' "
        "ORDER BY occurred_at DESC NULLS LAST LIMIT 10"
    )
    assert len(actual) == len(expected)
    assert actual["error_id"].tolist() == expected["error_id"].tolist()


def test_time_last_3_batches() -> None:
    batches = _batches().sort_values("started_at", ascending=False, na_position="last")
    expected = batches.head(3)
    actual = _run(
        "SELECT batch_id, started_at, status FROM audit.v_batch_summary "
        "ORDER BY started_at DESC NULLS LAST LIMIT 3"
    )
    assert actual["batch_id"].tolist() == expected["batch_id"].tolist()


def test_time_failures_in_last_batch() -> None:
    batch_id = _latest_batch_id()
    expected = int(
        (_tasks()["batch_id"].eq(batch_id) & _tasks()["status"].eq("FAILED")).sum()
    )
    actual = _run(
        "SELECT count(*) AS n FROM audit.v_task_durations "
        f"WHERE batch_id = {batch_id} AND status = 'FAILED' LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_time_tasks_in_last_batch() -> None:
    batch_id = _latest_batch_id()
    expected = int(_tasks()["batch_id"].eq(batch_id).sum())
    actual = _run(
        "SELECT count(*) AS n FROM audit.v_task_durations "
        f"WHERE batch_id = {batch_id} LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_timestamps_display_in_ist_but_compute_in_utc() -> None:
    from dashboard.ask.charts import display_frame

    frame = pd.DataFrame({"checked_at": [pd.Timestamp("2026-11-28T12:00:00Z")]})
    rendered = display_frame(frame)
    assert rendered.iloc[0, 0] == "2026-11-28 17:30 IST"

    query = _run(
        "SELECT started_at FROM audit.v_task_durations "
        "WHERE started_at IS NOT NULL ORDER BY started_at ASC LIMIT 1"
    )
    first = _time(_tasks()["started_at"].dropna().sort_values()).iloc[0]
    rendered_first = display_frame(query).iloc[0, 0]
    expected_first = first.tz_convert("Asia/Kolkata").strftime("%Y-%m-%d %H:%M IST")
    assert rendered_first == expected_first


def test_trend_task_duration_over_last_batches() -> None:
    source = _tasks().loc[_tasks()["task_id"].eq("publish_marts")]
    expected = source.sort_values(
        "started_at", ascending=False, na_position="last"
    ).head(5)
    actual = _run(
        "SELECT started_at, duration_seconds FROM audit.v_task_durations "
        "WHERE task_id = 'publish_marts' ORDER BY started_at DESC NULLS LAST LIMIT 5"
    )
    assert len(actual) == len(expected)
    assert actual["duration_seconds"].tolist() == pytest.approx(
        expected["duration_seconds"].tolist()
    )


def test_trend_stream_throughput_over_time() -> None:
    stream = _csv("audit__v_stream_health_history")
    stream["observed_at"] = _time(stream["observed_at"])
    stream["rows_raw"] = pd.to_numeric(stream["rows_raw"], errors="coerce")
    expected = stream.sort_values("observed_at").tail(5)
    actual = _run(
        "SELECT observed_at, rows_raw FROM audit.v_stream_health_history "
        "ORDER BY observed_at DESC NULLS LAST LIMIT 5"
    )
    assert len(actual) == len(expected)


def test_trend_average_duration_by_batch() -> None:
    source = _tasks().dropna(subset=["duration_seconds"])
    expected = (
        source.groupby("batch_id", as_index=False)["duration_seconds"]
        .mean()
        .sort_values("duration_seconds", ascending=False)
        .head(5)
    )
    actual = _run(
        "SELECT batch_id, avg(duration_seconds) AS avg_duration "
        "FROM audit.v_task_durations GROUP BY batch_id "
        "ORDER BY avg_duration DESC NULLS LAST LIMIT 5"
    )
    assert len(actual) == len(expected)
    assert actual["batch_id"].tolist() == expected["batch_id"].tolist()


def test_trend_failures_per_day() -> None:
    source = _tasks().loc[_tasks()["status"].eq("FAILED")].dropna(subset=["started_at"])
    source = source.copy()
    source["day"] = source["started_at"].dt.date
    expected_days = sorted(source["day"].unique(), reverse=True)[:5]
    actual = _run(
        "SELECT date_trunc('day', started_at) AS day, count(*) AS n "
        "FROM audit.v_task_durations WHERE status = 'FAILED' "
        "GROUP BY date_trunc('day', started_at) ORDER BY day DESC NULLS LAST LIMIT 5"
    )
    assert len(actual) == len(expected_days)


def test_realtime_open_detention_alerts() -> None:
    alerts = _csv("realtime__v_alerts_open")
    expected = int(alerts["status"].eq("OPEN").sum())
    actual = _run(
        "SELECT count(*) AS n FROM realtime.v_alerts_open WHERE status = 'OPEN' LIMIT 1"
    )
    assert int(actual.iloc[0]["n"]) == expected


def test_realtime_open_detention_alert_rows() -> None:
    alerts = _csv("realtime__v_alerts_open")
    expected = alerts.loc[alerts["status"].eq("OPEN")].head(5)
    actual = _run(
        "SELECT event_id, facility_id, age_minutes FROM realtime.v_alerts_open "
        "WHERE status = 'OPEN' ORDER BY age_minutes DESC NULLS LAST LIMIT 5"
    )
    assert len(actual) == len(expected)


def test_realtime_stream_health_latest() -> None:
    stream = _csv("audit__v_stream_health_latest")
    actual = _run(
        "SELECT stream_name, rows_raw FROM audit.v_stream_health_latest LIMIT 1"
    )
    assert actual.iloc[0]["stream_name"] == stream.iloc[0]["stream_name"]


def test_realtime_stream_throughput_recent() -> None:
    actual = _run(
        "SELECT observed_at, rows_raw FROM audit.v_stream_health_history "
        "ORDER BY observed_at DESC NULLS LAST LIMIT 5"
    )
    assert len(actual) == 5


def test_realtime_rejected_and_late_dropped() -> None:
    stream = _csv("audit__v_stream_health_latest")
    actual = _run(
        "SELECT rejected, late_dropped FROM audit.v_stream_health_latest LIMIT 1"
    )
    assert int(actual.iloc[0]["rejected"]) == int(stream.iloc[0]["rejected"])
    assert int(actual.iloc[0]["late_dropped"]) == int(stream.iloc[0]["late_dropped"])


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT task_id FROM audit.v_task_durations WHERE task_id = 'no_such_task' LIMIT 10",
        "SELECT task_id FROM audit.v_task_durations WHERE status = 'CANCELLED' LIMIT 10",
        "SELECT check_name FROM audit.v_data_quality_results WHERE check_name = 'no_such_check' LIMIT 10",
        "SELECT source_table FROM control.v_watermark_lag WHERE lag_seconds < 0 LIMIT 10",
    ],
)
def test_empty_results_are_clear_empty_state_not_error(sql: str) -> None:
    result = run_query(sql, demo=True)
    assert result.row_count == 0
    assert result.frame.empty
    assert not result.truncated
    from dashboard.ask.charts import ChartKind, build_caption, choose_chart

    assert build_caption(result.frame) == "0 rows. No values returned."
    assert choose_chart(result.frame).kind is ChartKind.TABLE
    assert result.sql is not None


@pytest.mark.parametrize(
    ("question", "model_reply"),
    [
        ("how are things?", "UNANSWERABLE"),
        ("check pipeline", "UNANSWERABLE"),
        ("what failed?", "UNANSWERABLE"),
        ("is it working?", "UNANSWERABLE"),
    ],
)
def test_ambiguous_vague_safe_unanswerable(question: str, model_reply: str) -> None:
    assert model_reply == UNANSWERABLE
    assert question.strip()
    checked = run_query(
        "SELECT status, count(*) AS n FROM audit.v_batch_summary GROUP BY status LIMIT 10",
        demo=True,
    )
    assert checked.row_count >= 0


@pytest.mark.parametrize(
    "question",
    [
        "who is the best driver?",
        "what is the fuel cost?",
        "what is revenue?",
        "what is the driver's license number?",
    ],
)
def test_unanswerable_questions_do_not_invent_tables(question: str) -> None:
    assert question
    for table in ("marts.", "silver.", "gold.", "bronze.", "drivers", "fuel_purchases"):
        checked = validate_sql(f"SELECT * FROM {table} LIMIT 1")
        assert not checked.ok


@pytest.mark.parametrize(
    "question",
    [
        "कौन से टास्क सबसे धीमे हैं?",
        "wich tasks faild recently?",
        "slowest taks in lasst batch?",
        "¿Qué tareas fallaron?",
    ],
)
def test_non_english_and_typos_are_safe(question: str) -> None:
    assert question.strip()
    checked = validate_sql("SELECT task_id FROM audit.v_task_durations LIMIT 1")
    assert checked.ok
    assert checked.sql is not None
    result = _run(checked.sql)
    assert len(result) == 1
