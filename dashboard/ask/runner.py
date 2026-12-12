"""Execute validated read-only SELECTs against live Postgres or recorded fixtures."""

from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import sqlglot
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlglot import exp

from dashboard import config
from dashboard.ask.sql_guard import validate_sql
from dashboard.data import engine
from dashboard.helpers.clock import now as dashboard_now

log = logging.getLogger(__name__)

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
_DEMO_NOTICE = "Replay of recorded data, not live"
_DEFAULT_TIMEOUT_SECONDS = 10.0
_FIXTURE_SCHEMAS = ("audit", "control", "realtime")


class QueryError(Exception):
    """Safe query failure carrying only a stable reason code."""

    def __init__(self, reason_code: str) -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)


@dataclass(frozen=True)
class RunResult:
    """Query output plus safe execution metadata."""

    frame: pd.DataFrame
    row_count: int
    truncated: bool
    read_at: datetime
    sql: str
    views: tuple[str, ...]
    applied_limit: int
    demo: bool

    @property
    def notice(self) -> str:
        return _DEMO_NOTICE if self.demo else ""


def _sql_with_limit(sql: str, limit: int) -> str:
    expression = sqlglot.parse_one(sql, read="postgres")
    if not isinstance(expression, exp.Select):
        raise QueryError("GUARD_REJECTED")
    limit_node = expression.args.get("limit")
    if not isinstance(limit_node, exp.Limit):
        raise QueryError("GUARD_REJECTED")
    limit_node.set("expression", exp.Literal.number(limit))
    return expression.sql(dialect="postgres")


def _timeout_ms() -> int:
    raw = os.environ.get(
        "ASK_STATEMENT_TIMEOUT_SECONDS", str(_DEFAULT_TIMEOUT_SECONDS)
    ).strip()
    try:
        seconds = float(raw)
    except ValueError as exc:
        raise QueryError("CONFIG_INVALID") from exc
    if not math.isfinite(seconds) or seconds <= 0:
        raise QueryError("CONFIG_INVALID")
    return max(1, int(seconds * 1000))


def _quote_sql_literal(value: str) -> str:
    return value.replace("'", "''")


def _run_postgres(sql: str, *, timeout_ms: int) -> pd.DataFrame:
    if not engine.db_configured():
        raise QueryError("CONFIG_MISSING")
    try:
        with engine.get_engine().connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text("SET LOCAL TIME ZONE 'UTC'"))
            conn.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))
            result = conn.execute(text(sql))
            rows = result.fetchall()
            columns = list(result.keys())
    except SQLAlchemyError as exc:
        log.warning("ask query failed error_type=%s", type(exc).__name__)
        origin = type(getattr(exc, "orig", None)).__name__
        reason = "QUERY_TIMEOUT" if "QueryCanceled" in origin else "QUERY_FAILED"
        raise QueryError(reason) from None
    except (FileNotFoundError, KeyError, OSError, TypeError):
        log.warning("ask query could not start error_type=CONFIG")
        raise QueryError("CONFIG_MISSING") from None
    except ValueError:
        log.warning("ask query failed error_type=VALUE")
        raise QueryError("QUERY_FAILED") from None

    try:
        return pd.DataFrame(rows, columns=columns)
    except (TypeError, ValueError):
        raise QueryError("TYPE_DRIFT") from None


def _demo_connection() -> duckdb.DuckDBPyConnection:
    if not _FIXTURES.exists():
        raise QueryError("FIXTURE_MISSING")
    conn = duckdb.connect(":memory:")
    try:
        # DATE_TRUNC on TIMESTAMPTZ follows the session time zone
        conn.execute("SET TimeZone = 'UTC'")
        for schema_name in _FIXTURE_SCHEMAS:
            conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema_name}")
        for csv_path in sorted(_FIXTURES.glob("*.csv")):
            if "__" not in csv_path.stem:
                continue
            schema_name, view_name = csv_path.stem.split("__", 1)
            if schema_name not in _FIXTURE_SCHEMAS:
                continue
            csv_literal = _quote_sql_literal(csv_path.resolve().as_posix())
            conn.execute(
                f"CREATE VIEW {schema_name}.{view_name} AS "
                f"SELECT * FROM read_csv('{csv_literal}', header=true, nullstr='')"
            )
    except (duckdb.Error, OSError):
        conn.close()
        log.warning("ask demo fixtures could not load error_type=FIXTURE")
        raise QueryError("FIXTURE_MISSING") from None
    return conn


def _run_duckdb(sql: str) -> pd.DataFrame:
    conn = _demo_connection()
    try:
        result = conn.execute(sql)
        rows = result.fetchall()
        columns = [column[0] for column in (result.description or [])]
        return pd.DataFrame(rows, columns=columns)
    except duckdb.Error:
        log.warning("ask demo query failed error_type=DUCKDB")
        raise QueryError("QUERY_FAILED") from None
    except (TypeError, ValueError):
        raise QueryError("TYPE_DRIFT") from None
    finally:
        conn.close()


def run_query(
    sql: str,
    *,
    max_rows: int | None = None,
    demo: bool | None = None,
) -> RunResult:
    """Validate and run one query; all failures are safe typed reason codes."""
    checked = validate_sql(sql, max_rows=max_rows)
    if not checked.ok or checked.sql is None:
        raise QueryError(checked.reason or "GUARD_REJECTED")

    use_demo = config.demo_enabled() if demo is None else demo
    safe_sql = checked.sql
    timeout_ms = _timeout_ms() if not use_demo else 0

    def execute(query: str) -> pd.DataFrame:
        if use_demo:
            return _run_duckdb(query)
        return _run_postgres(query, timeout_ms=timeout_ms)

    frame = execute(safe_sql)
    applied_limit = checked.applied_limit
    row_count = len(frame)
    truncated = False
    if applied_limit > 0 and row_count == applied_limit:
        probe_sql = _sql_with_limit(safe_sql, applied_limit + 1)
        truncated = len(execute(probe_sql)) > applied_limit

    return RunResult(
        frame=frame,
        row_count=row_count,
        truncated=truncated,
        read_at=dashboard_now(),
        sql=safe_sql,
        views=checked.views,
        applied_limit=applied_limit,
        demo=use_demo,
    )
