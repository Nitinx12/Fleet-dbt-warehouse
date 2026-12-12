"""Live read-only execution and DuckDB replay over allowlisted fixtures."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Self

import pandas as pd
import pytest
from sqlalchemy.exc import SQLAlchemyError

from dashboard.ask import runner
from dashboard.data import registry


def test_demo_runs_validated_sql_over_fixture_views() -> None:
    result = runner.run_query(
        "SELECT task_id FROM audit.v_task_durations LIMIT 1",
        demo=True,
    )
    assert isinstance(result.frame, pd.DataFrame)
    assert list(result.frame.columns) == ["task_id"]
    assert result.row_count == 1
    assert result.truncated is True
    assert result.applied_limit == 1
    assert result.views == ("audit.v_task_durations",)
    assert result.sql == "SELECT task_id FROM audit.v_task_durations LIMIT 1"
    assert result.read_at.tzinfo is UTC
    assert result.demo is True
    assert result.notice == "Replay of recorded data, not live"


def test_demo_read_at_is_utc() -> None:
    result = runner.run_query(
        "SELECT count(*) AS n FROM control.v_batch_current", demo=True
    )
    assert result.read_at.utcoffset() == datetime.now(tz=UTC).utcoffset()
    assert result.frame.iloc[0]["n"] >= 0


def test_demo_count_star_shape() -> None:
    result = runner.run_query(
        "SELECT count(*) AS n FROM audit.v_task_durations LIMIT 1",
        demo=True,
    )
    assert list(result.frame.columns) == ["n"]
    assert result.row_count == 1
    assert result.truncated is False
    assert int(result.frame.iloc[0]["n"]) >= 0


def test_demo_category_numeric_shape() -> None:
    result = runner.run_query(
        "SELECT status, count(*) AS n FROM audit.v_task_durations GROUP BY status LIMIT 10",
        demo=True,
    )
    assert list(result.frame.columns) == ["status", "n"]
    assert result.row_count >= 1


def test_demo_time_numeric_shape() -> None:
    result = runner.run_query(
        "SELECT date_trunc('day', started_at) AS day, count(*) AS n "
        "FROM audit.v_task_durations GROUP BY date_trunc('day', started_at) LIMIT 10",
        demo=True,
    )
    assert list(result.frame.columns) == ["day", "n"]
    assert result.row_count >= 1


def test_demo_zero_limit() -> None:
    result = runner.run_query(
        "SELECT task_id FROM audit.v_task_durations LIMIT 0", demo=True
    )
    assert result.row_count == 0
    assert result.truncated is False
    assert result.applied_limit == 0


def test_demo_all_fixture_views_are_registered() -> None:
    for view in registry.load_views():
        result = runner.run_query(
            f"SELECT count(*) AS n FROM {view} LIMIT 1", demo=True
        )
        assert result.row_count == 1


def test_guard_rejection_runs_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def fail_connection() -> Any:
        nonlocal called
        called = True
        raise AssertionError("must not connect")

    monkeypatch.setattr(runner.engine, "get_engine", fail_connection)
    with pytest.raises(runner.QueryError) as exc_info:
        runner.run_query("DROP TABLE audit.v_task_durations", demo=False)
    assert exc_info.value.reason_code == "NOT_SELECT"
    assert called is False


def test_safe_query_error_state(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(runner.QueryError) as exc_info:
        runner.run_query(
            "SELECT cast(task_id as int) AS n FROM audit.v_task_durations LIMIT 1",
            demo=True,
        )
    assert exc_info.value.reason_code in {"QUERY_FAILED", "TYPE_DRIFT"}
    assert str(exc_info.value) in {"QUERY_FAILED", "TYPE_DRIFT"}


class FakeResult:
    def __init__(self, rows: list[tuple[object, ...]], columns: list[str]) -> None:
        self._rows = rows
        self._columns = columns

    def fetchall(self) -> list[tuple[object, ...]]:
        return self._rows

    def keys(self) -> list[str]:
        return self._columns


class FakeConnection:
    def __init__(self, result: FakeResult) -> None:
        self.result = result
        self.calls: list[str] = []

    def execute(self, statement: object, params: object | None = None) -> FakeResult:
        sql = str(statement)
        self.calls.append(sql)
        return self.result

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class FakeEngine:
    def __init__(self, result: FakeResult) -> None:
        self.connection = FakeConnection(result)

    def connect(self) -> FakeConnection:
        return self.connection


def test_live_runs_inside_read_only_transaction_with_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ASK_STATEMENT_TIMEOUT_SECONDS", raising=False)
    result = FakeResult([(1, "SUCCEEDED")], ["task_log_id", "status"])
    fake_engine = FakeEngine(result)
    monkeypatch.setattr(runner.engine, "db_configured", lambda: True)
    monkeypatch.setattr(runner.engine, "get_engine", lambda: fake_engine)

    output = runner.run_query(
        "SELECT task_log_id, status FROM audit.v_task_durations LIMIT 1",
        demo=False,
    )

    assert output.frame.equals(pd.DataFrame([(1, "SUCCEEDED")], columns=result.keys()))
    assert fake_engine.connection.calls[0] == "SET TRANSACTION READ ONLY"
    assert fake_engine.connection.calls[1] == "SET LOCAL TIME ZONE 'UTC'"
    assert fake_engine.connection.calls[2] == "SET LOCAL statement_timeout = 10000"
    assert fake_engine.connection.calls[3] == output.sql
    assert not any("WRITE" in call.upper() for call in fake_engine.connection.calls)


def test_demo_connection_session_timezone_is_utc() -> None:
    conn = runner._demo_connection()
    try:
        row = conn.execute("SELECT current_setting('TimeZone')").fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row[0] == "UTC"


def test_live_timeout_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASK_STATEMENT_TIMEOUT_SECONDS", "2.5")
    assert runner._timeout_ms() == 2500


def test_live_config_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner.engine, "db_configured", lambda: False)
    with pytest.raises(runner.QueryError) as exc_info:
        runner.run_query(
            "SELECT task_id FROM audit.v_task_durations LIMIT 1", demo=False
        )
    assert exc_info.value.reason_code == "CONFIG_MISSING"


def test_live_sqlalchemy_errors_are_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenConnection(FakeConnection):
        def execute(
            self, statement: object, params: object | None = None
        ) -> FakeResult:
            raise SQLAlchemyError("secret backend detail")

    class BrokenEngine:
        def connect(self) -> BrokenConnection:
            return BrokenConnection(FakeResult([], []))

    monkeypatch.setattr(runner.engine, "db_configured", lambda: True)
    monkeypatch.setattr(runner.engine, "get_engine", lambda: BrokenEngine())
    with pytest.raises(runner.QueryError) as exc_info:
        runner.run_query(
            "SELECT task_id FROM audit.v_task_durations LIMIT 1", demo=False
        )
    assert exc_info.value.reason_code == "QUERY_FAILED"
    assert "secret backend detail" not in str(exc_info.value)
