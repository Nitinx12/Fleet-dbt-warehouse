"""SQL guard allowlist, injection rejection and limit hardening."""

from __future__ import annotations

import pytest

from dashboard.ask.sql_guard import validate_sql


def _ok(sql: str, *, max_rows: int | None = None):
    result = validate_sql(sql, max_rows=max_rows)
    assert result.ok, result.reason
    assert result.sql is not None
    return result


def _reject(sql: str, *, max_rows: int | None = None) -> str:
    result = validate_sql(sql, max_rows=max_rows)
    assert not result.ok
    assert result.sql is None
    assert result.reason
    return result.reason


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT task_id, duration_seconds FROM audit.v_task_durations LIMIT 10",
        "SELECT task_id FROM audit.v_task_durations ORDER BY duration_seconds DESC NULLS LAST LIMIT 5",
        "SELECT status, count(*) AS n FROM audit.v_task_durations GROUP BY status ORDER BY n DESC NULLS LAST LIMIT 5",
        "SELECT pipeline_name, sum(duration_seconds) AS total FROM audit.v_task_durations GROUP BY pipeline_name LIMIT 5",
        "SELECT avg(duration_seconds) AS avg_duration FROM audit.v_task_durations LIMIT 1",
        "SELECT min(started_at) AS first_started, max(started_at) AS last_started FROM audit.v_task_durations LIMIT 1",
        "SELECT max(duration_seconds) AS max_duration FROM audit.v_task_durations LIMIT 1",
        "SELECT round(avg(duration_seconds), 2) AS avg_duration FROM audit.v_task_durations LIMIT 1",
        "SELECT coalesce(error_message, 'none') AS message FROM audit.v_task_durations LIMIT 1",
        "SELECT date_trunc('day', started_at) AS day, count(*) AS n FROM audit.v_task_durations GROUP BY date_trunc('day', started_at) LIMIT 10",
        "SELECT extract(epoch from started_at) AS epoch FROM audit.v_task_durations LIMIT 1",
        "SELECT lower(task_id) AS task_name FROM audit.v_task_durations LIMIT 1",
        "SELECT upper(status) AS status_name FROM audit.v_task_durations LIMIT 1",
        "SELECT now() AS checked_at FROM audit.v_task_durations LIMIT 1",
        "SELECT cast(duration_seconds as int) AS duration_int FROM audit.v_task_durations LIMIT 1",
        "SELECT CAST(duration_seconds AS numeric) AS duration_num FROM audit.v_task_durations LIMIT 1",
        "WITH failed AS (SELECT task_id FROM audit.v_task_durations WHERE status = 'FAILED') SELECT task_id FROM failed LIMIT 5",
        "SELECT t.task_id, b.pipeline_name FROM audit.v_task_durations AS t JOIN audit.v_batch_summary AS b ON t.batch_id = b.batch_id LIMIT 5",
        "SELECT task_id FROM audit.v_task_durations WHERE task_id = 'x''; DROP TABLE audit.v_task_durations; --' LIMIT 1",
        "SELECT batch_id FROM control.v_batch_current LIMIT 1",
        "SELECT event_id FROM realtime.v_alerts_open LIMIT 1",
    ],
)
def test_allowed_queries(sql: str) -> None:
    result = _ok(sql)
    assert result.applied_limit >= 1
    assert result.views


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE audit.v_task_durations",
        "DROP TABLE audit.v_task_durations; SELECT 1",
        "DELETE FROM audit.v_task_durations",
        "UPDATE audit.v_task_durations SET status = 'FAILED'",
        "INSERT INTO audit.v_task_durations SELECT * FROM audit.v_task_durations",
        "SELECT task_id FROM audit.v_task_durations; SELECT task_id FROM audit.v_task_durations",
        "SELECT task_id FROM audit.v_task_durations; DROP TABLE audit.v_task_durations",
        "SELECT task_id FROM audit.v_task_durations;;",
        "COPY audit.v_task_durations TO STDOUT",
        "SET statement_timeout = 0",
        "CALL some_proc()",
        "DO $$ BEGIN END $$",
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "CREATE TABLE audit.x AS SELECT task_id FROM audit.v_task_durations",
        "SELECT task_id FROM audit.v_task_durations INTO audit.x",
    ],
)
def test_rejected_statements(sql: str) -> None:
    _reject(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT task_id FROM audit.v_does_not_exist LIMIT 1",
        "SELECT task_id FROM v_task_durations LIMIT 1",
        "SELECT task_id FROM public.audit.v_task_durations LIMIT 1",
        "SELECT task_id FROM marts.mart_sales_daily LIMIT 1",
        "SELECT task_id FROM mart_sales_daily LIMIT 1",
        "SELECT trip_id FROM silver.trips LIMIT 1",
        "SELECT trip_id FROM gold.fct_trips LIMIT 1",
        "SELECT event_id FROM bronze.mysql__trips LIMIT 1",
        "SELECT rolname FROM pg_catalog.pg_authid LIMIT 1",
        "SELECT table_name FROM pg_catalog.pg_tables LIMIT 1",
        "SELECT table_name FROM information_schema.tables LIMIT 1",
        "SELECT column_name FROM information_schema.columns LIMIT 1",
        "SELECT pg_catalog.pg_authid.rolname FROM audit.v_task_durations LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations, pg_catalog.pg_tables LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations JOIN pg_catalog.pg_tables ON true LIMIT 1",
    ],
)
def test_rejected_tables(sql: str) -> None:
    _reject(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM audit.v_task_durations LIMIT 1",
        "SELECT * FROM audit.v_task_durations",
        "SELECT task_id, * FROM audit.v_task_durations LIMIT 1",
        "SELECT audit.v_task_durations.* FROM audit.v_task_durations LIMIT 1",
        "SELECT t.* FROM audit.v_task_durations AS t LIMIT 1",
    ],
)
def test_select_star_rejected(sql: str) -> None:
    assert _reject(sql) == "SELECT_STAR"


def test_count_star_allowed_but_table_star_rejected() -> None:
    _ok("SELECT count(*) AS n FROM audit.v_task_durations LIMIT 1")
    _reject(
        "SELECT count(audit.v_task_durations.*) AS n FROM audit.v_task_durations LIMIT 1"
    )


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT not_a_column FROM audit.v_task_durations LIMIT 1",
        "SELECT task_id, not_a_column FROM audit.v_task_durations LIMIT 1",
        "SELECT check_name FROM audit.v_task_durations LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations WHERE not_a_column = 1 LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations ORDER BY not_a_column LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations GROUP BY not_a_column LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations AS t ORDER BY t.not_a_column LIMIT 1",
        "WITH x AS (SELECT not_a_column FROM audit.v_task_durations) SELECT * FROM x LIMIT 1",
    ],
)
def test_unknown_columns_rejected(sql: str) -> None:
    assert _reject(sql) in {"UNKNOWN_COLUMN", "SELECT_STAR", "UNKNOWN_VIEW"}


def test_unknown_column_is_not_allowed_from_other_view() -> None:
    assert _reject("SELECT check_name FROM audit.v_task_durations LIMIT 1") == (
        "UNKNOWN_COLUMN"
    )


@pytest.mark.parametrize(
    "func",
    [
        "pg_sleep(1)",
        "pg_read_file('x')",
        "pg_write_file('x','y')",
        "set_config('x','y',true)",
        "lo_import('x')",
        "lo_export(1,'x')",
        "lo_open(1, 393216)",
        "dblink('x','SELECT 1')",
        "dblink_exec('x','SELECT 1')",
        "current_setting('x')",
        "inet_server_addr()",
        "foo()",
        "pg_terminate_backend(1)",
        "pg_advisory_lock(1)",
    ],
)
def test_dangerous_and_unknown_functions_rejected(func: str) -> None:
    _reject(f"SELECT {func} FROM audit.v_task_durations LIMIT 1")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT task_id FROM audit.v_task_durations LIMIT 1 -- hidden",
        "SELECT task_id FROM audit.v_task_durations LIMIT 1 /* hidden */",
        "SELECT /* hidden */ task_id FROM audit.v_task_durations LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations LIMIT 1; DROP TABLE audit.v_task_durations --",
        "SELECT task_id FROM audit.v_task_durations /* ; DROP TABLE audit.v_task_durations */ LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations LIMIT 1; /* hidden */",
    ],
)
def test_comments_rejected(sql: str) -> None:
    assert _reject(sql) == "COMMENT_NOT_ALLOWED"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT task_id FROM (SELECT task_id FROM audit.v_task_durations) AS x LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations WHERE task_id IN (SELECT task_id FROM audit.v_task_durations) LIMIT 1",
        "SELECT (SELECT count(*) FROM audit.v_task_durations) AS n FROM audit.v_task_durations LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations WHERE EXISTS (SELECT 1 FROM audit.v_task_durations) LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations UNION SELECT task_id FROM audit.v_task_durations LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations JOIN LATERAL (SELECT 1) AS x ON true LIMIT 1",
    ],
)
def test_subquery_sources_and_set_operations_rejected(sql: str) -> None:
    _reject(sql)


@pytest.mark.parametrize(
    "source",
    [
        "audit.v_task_durations()",
        "unnest(ARRAY[1, 2])",
        "generate_series(1, 10)",
        "pg_read_file('x')",
        "pg_ls_dir('x')",
    ],
)
def test_table_functions_rejected(source: str) -> None:
    _reject(f"SELECT task_id FROM {source} LIMIT 1")


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "   ",
        "SELECT task_id FROM audit.v_task_durations LIMIT 1\x00",
        "SELEC task_id FROM audit.v_task_durations LIMIT 1",
        "SELECT task_id FROM audit.v_task_durations LIMIT 1; junk",
        "SELECT 'unterminated FROM audit.v_task_durations",
    ],
)
def test_unparseable_and_empty_rejected(sql: str) -> None:
    _reject(sql)


def test_missing_limit_added() -> None:
    result = _ok("SELECT task_id FROM audit.v_task_durations")
    assert result.sql is not None
    assert "LIMIT 200" in result.sql
    assert result.applied_limit == 200


def test_existing_limit_kept() -> None:
    result = _ok("SELECT task_id FROM audit.v_task_durations LIMIT 10")
    assert result.sql is not None
    assert "LIMIT 10" in result.sql
    assert result.applied_limit == 10


def test_huge_limit_capped() -> None:
    result = _ok("SELECT task_id FROM audit.v_task_durations LIMIT 999999")
    assert result.sql is not None
    assert "LIMIT 999999" not in result.sql
    assert "LIMIT 200" in result.sql
    assert result.applied_limit == 200


def test_configured_maximum_applied() -> None:
    result = _ok("SELECT task_id FROM audit.v_task_durations LIMIT 50", max_rows=10)
    assert result.sql is not None
    assert "LIMIT 10" in result.sql
    assert result.applied_limit == 10


def test_missing_limit_uses_configured_maximum() -> None:
    result = _ok("SELECT task_id FROM audit.v_task_durations", max_rows=10)
    assert result.sql is not None
    assert "LIMIT 10" in result.sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT task_id FROM audit.v_task_durations LIMIT -1",
        "SELECT task_id FROM audit.v_task_durations LIMIT NULL",
        "SELECT task_id FROM audit.v_task_durations LIMIT ALL",
        "SELECT task_id FROM audit.v_task_durations LIMIT 1 + 1",
        "SELECT task_id FROM audit.v_task_durations LIMIT 1.5",
        "SELECT task_id FROM audit.v_task_durations FETCH FIRST 3 ROWS ONLY",
    ],
)
def test_invalid_limit_rejected(sql: str) -> None:
    _reject(sql)


def test_zero_limit_allowed_and_not_negative() -> None:
    result = _ok("SELECT task_id FROM audit.v_task_durations LIMIT 0")
    assert result.applied_limit == 0


def test_limit_with_offset_supported() -> None:
    result = _ok("SELECT task_id FROM audit.v_task_durations LIMIT 5 OFFSET 2")
    assert result.applied_limit == 5


def test_guard_result_badge() -> None:
    result = _ok("SELECT task_id FROM audit.v_task_durations LIMIT 10")
    assert result.badge == (
        "Guard passed: SELECT only, audit.v_task_durations, LIMIT 10"
    )
    rejected = validate_sql("DROP TABLE audit.v_task_durations")
    assert rejected.badge.startswith("Guard rejected:")
    assert rejected.reason_code == rejected.reason
