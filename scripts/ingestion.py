"""Extract MySQL and MongoDB sources into bronze, with watermarks and audit rows."""

from __future__ import annotations

import argparse
import logging
import os
import re
import sys
from collections.abc import Iterator, Sequence
from contextlib import closing, nullcontext
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from pymongo import ReadPreference
from pymongo.errors import PyMongoError
from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # direct script run

from scripts.bronze_reconciliation import compare, inventory
from utils import audit
from utils.connection import (
    get_mongo_db,
    get_mysql_engine,
    get_postgres_engine,
    open_databricks_connection,
)
from utils.logger import get_logger

log = get_logger("ingestion", console_level=logging.INFO)

CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts" / "sources"
PIPELINE_NAME = "fleet_daily"
DAG_ID = "fleet_daily_load"
CHUNK_SIZE = 5000
_CONTRACT_KEYS = ("source", "landing_table", "primary_key", "extraction", "columns")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MYSQL_TO_PG = {
    "varchar": "text",
    "char": "text",
    "text": "text",
    "mediumtext": "text",
    "longtext": "text",
    "tinytext": "text",
    "enum": "text",
    "set": "text",
    "bigint": "bigint",
    "int": "integer",
    "integer": "integer",
    "mediumint": "integer",
    "smallint": "integer",
    "tinyint": "integer",
    "double": "double precision",
    "float": "double precision",
    "decimal": "numeric",
    "numeric": "numeric",
    "date": "date",
    "datetime": "timestamp",
    "timestamp": "timestamp",
    "time": "text",
    "year": "text",
    "json": "text",
}


@dataclass(frozen=True)
class Source:
    """One registered source object: where it lives and how it loads."""

    source_table_id: int
    system: str
    schema: str
    table: str
    target: str
    load_type: str
    cursor: str | None
    watermark_type: str | None
    pk: tuple[str, ...]
    columns: tuple[str, ...]
    lookback_days: int = 0
    minimums: tuple[tuple[str, Decimal], ...] = ()


@dataclass(frozen=True)
class Stats:
    """What one table load produced, for the end-of-run report."""

    table: str
    mode: str
    extracted: int
    source_rows: int
    bronze_rows: int
    watermark: str | None


@dataclass(frozen=True)
class BackfillWindow:
    """A source date range with both calendar days included."""

    start: date
    end: date

    @property
    def end_exclusive(self) -> date:
        """The first day outside the requested interval."""
        return self.end + timedelta(days=1)


class DeleteSafetyError(ValueError):
    """The evidence cannot safely authorize the pending deletes."""


class IngestValidationError(ValueError):
    """A source extract violates its business key or numeric contract."""


def _scalar(value: str) -> Any:
    """Unquote a YAML scalar; plain digits become ints."""
    value = value.strip().strip("'\"")
    return int(value) if value.isdigit() else value


def read_contract(path: Path) -> dict[str, Any]:
    """Parse the subset of the generated contract YAML ingestion needs."""
    contract: dict[str, Any] = {}
    key: str | None = None
    item: dict[str, Any] | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        body = line.strip()

        if indent == 0:
            item = None
            if body.startswith("- "):
                if contract.get(key) is None:
                    contract[key] = []
                if key == "columns":
                    item = {}
                    name, sep, value = body[2:].partition(":")
                    if sep:
                        item[name.strip()] = _scalar(value)
                    contract[key].append(item)
                else:
                    contract[key].append(_scalar(body[2:]))
                continue
            name, sep, value = body.partition(":")
            if not sep:
                continue
            key = name.strip()
            if key in _CONTRACT_KEYS:
                contract[key] = _scalar(value) if value.strip() else None
            continue

        if key not in _CONTRACT_KEYS:
            continue
        if key == "columns":
            if item is not None:
                name, sep, value = body.partition(":")
                if sep:
                    item[name.strip()] = _scalar(value)
            continue
        if contract.get(key) is None:
            contract[key] = {}
        name, sep, value = body.partition(":")
        if sep:
            contract[key][name.strip()] = _scalar(value)

    missing = [k for k in _CONTRACT_KEYS if contract.get(k) in (None, [])]
    if missing:
        raise ValueError(f"{path.name}: contract is missing {', '.join(missing)}")
    if isinstance(contract["primary_key"], str):
        contract["primary_key"] = [contract["primary_key"]]
    return contract


def _ident(name: str, where: str) -> str:
    """Reject anything that is not a plain SQL identifier."""
    if not _IDENT.match(name):
        raise ValueError(f"{where}: unsafe identifier {name!r}")
    return name


def _minimums(contract: dict[str, Any]) -> tuple[tuple[str, Decimal], ...]:
    """Return the declared finite numeric bounds without changing source values."""
    bounds = []
    for column in contract["columns"]:
        if "min" not in column:
            continue
        name = column["name"]
        kind = column.get("staged_type", column.get("type", ""))
        try:
            minimum = Decimal(str(column["min"]))
        except InvalidOperation as error:
            raise ValueError(
                f"{contract['source']}.{name}: invalid numeric minimum"
            ) from error
        if (
            not isinstance(kind, str)
            or not kind.startswith(("int", "decimal"))
            or not minimum.is_finite()
        ):
            raise ValueError(f"{contract['source']}.{name}: invalid numeric minimum")
        bounds.append((name, minimum))
    return tuple(bounds)


def _registry_row(contract: dict[str, Any]) -> dict[str, Any]:
    """Map a contract onto one control.source_table row."""
    system, schema, table = contract["source"].split(".")
    target_schema, target = contract["landing_table"].split(".")
    _ident(schema, contract["source"])
    _ident(table, contract["source"])
    _ident(target, contract["landing_table"])
    if target_schema != "bronze":
        raise ValueError(f"{contract['source']}: landing schema must be bronze")

    mode = contract["extraction"].get("mode")
    if mode not in {"incremental", "full_replace"}:
        raise ValueError(f"{contract['source']}: unknown extraction mode {mode!r}")
    incremental = mode == "incremental"
    cursor = contract["extraction"].get("cursor") if incremental else None
    if incremental and not cursor:
        raise ValueError(f"{contract['source']}: incremental needs a cursor")
    lookback = contract["extraction"].get("lookback_days", 0)
    if type(lookback) is not int or lookback < 0:
        raise ValueError(
            f"{contract['source']}: lookback_days must be a non-negative integer"
        )

    watermark_type = None
    if incremental:
        column = next(c for c in contract["columns"] if c["name"] == cursor)
        staged = column.get("staged_type") or column.get("type")
        watermark_type = "DATE" if staged == "date" else "TIMESTAMP"

    return {
        "system": system,
        "schema": schema,
        "table": table,
        "target": target,
        "load_type": "INCREMENTAL" if incremental else "FULL",
        "cursor": cursor,
        "lookback_days": lookback,
        "watermark_type": watermark_type,
        "pk": [_ident(k, contract["source"]) for k in contract["primary_key"]],
        "columns": [_ident(c["name"], contract["source"]) for c in contract["columns"]],
        "minimums": _minimums(contract),
    }


def _ensure_registry(
    pg: Engine, contracts: list[dict[str, Any]], dag_id: str = DAG_ID
) -> list[Source]:
    """Upsert the pipeline and every contract into control; return load-ordered sources."""
    rows = [_registry_row(c) for c in contracts]
    rows.sort(key=lambda r: (r["load_type"] != "FULL", r["table"]))
    full_index = 0
    inc_index = 0
    for row in rows:
        if row["load_type"] == "FULL":
            full_index += 1
            row["load_order"] = full_index * 10
        else:
            inc_index += 1
            row["load_order"] = 100 + inc_index * 10

    sources: list[Source] = []
    with pg.begin() as conn:
        pipeline_id = conn.execute(
            text(
                """
                INSERT INTO control.pipeline
                    (pipeline_name, airflow_dag_id, description, schedule_cron, owner)
                VALUES
                    (:name, :dag, 'MySQL and MongoDB sources into bronze',
                     '0 2 * * *', 'data-engineering')
                ON CONFLICT (pipeline_name) DO UPDATE
                   SET airflow_dag_id = EXCLUDED.airflow_dag_id,
                       is_active = TRUE
                RETURNING pipeline_id
                """
            ),
            {"name": PIPELINE_NAME, "dag": dag_id},
        ).scalar_one()

        for row in rows:
            source_table_id = conn.execute(
                text(
                    """
                    INSERT INTO control.source_table
                        (pipeline_id, source_system, source_schema, source_table,
                         target_schema, target_table, load_type, watermark_column,
                         watermark_data_type, primary_key_columns, load_order)
                    VALUES
                        (:pipeline_id, :system, :schema, :table, 'bronze', :target,
                         :load_type, :cursor, :watermark_type, :pk, :load_order)
                    ON CONFLICT (source_system, source_schema, source_table) DO UPDATE
                       SET target_table = EXCLUDED.target_table,
                           load_type = EXCLUDED.load_type,
                           watermark_column = EXCLUDED.watermark_column,
                           watermark_data_type = EXCLUDED.watermark_data_type,
                           primary_key_columns = EXCLUDED.primary_key_columns,
                           load_order = EXCLUDED.load_order,
                           is_active = TRUE
                    RETURNING source_table_id
                    """
                ),
                {"pipeline_id": pipeline_id, **row},
            ).scalar_one()
            sources.append(
                Source(
                    source_table_id=source_table_id,
                    system=row["system"],
                    schema=row["schema"],
                    table=row["table"],
                    target=row["target"],
                    load_type=row["load_type"],
                    cursor=row["cursor"],
                    lookback_days=row["lookback_days"],
                    watermark_type=row["watermark_type"],
                    pk=tuple(row["pk"]),
                    columns=tuple(row["columns"]),
                    minimums=row["minimums"],
                )
            )
    log.info("control registry ready: %s source tables", len(sources))
    return sources


def _start_batch(pg: Engine, run_id: str, dag_id: str = DAG_ID) -> int:
    """Open the control batch for this script run."""
    with pg.begin() as conn:
        return int(
            conn.execute(
                text(
                    """
                    SELECT control.start_batch(
                        :pipeline_name, :dag_id, :run_id, :logical_date,
                        'ingestion_script')
                    """
                ),
                {
                    "pipeline_name": PIPELINE_NAME,
                    "dag_id": dag_id,
                    "run_id": run_id,
                    "logical_date": datetime.now(UTC),
                },
            ).scalar_one()
        )


def _finish_batch(
    pg: Engine, batch_id: int, status: str, message: str | None = None
) -> None:
    """Close the batch; FAILED also lands in audit.pipeline_run_log."""
    with pg.begin() as conn:
        conn.execute(
            text("SELECT control.finish_batch(:batch_id, :status, :message)"),
            {"batch_id": batch_id, "status": status, "message": message},
        )


def _watermark(pg: Engine, spec: Source) -> str | None:
    """Current watermark for an incremental source; NULL means never loaded."""
    if spec.load_type != "INCREMENTAL":
        return None
    with pg.connect() as conn:
        return conn.execute(
            text("SELECT control.get_watermark(:source_table_id)"),
            {"source_table_id": spec.source_table_id},
        ).scalar()


def _advance_watermark(
    pg: Engine | Connection, spec: Source, batch_id: int, value: str
) -> bool:
    """Advance a checkpoint unless the source maximum fell after a deletion."""
    with nullcontext(pg) if isinstance(pg, Connection) else pg.begin() as conn:
        advance = conn.execute(
            text(
                "SELECT control.advance_watermark(:source_table_id, :batch_id, :value) "
                "WHERE NOT control.watermark_is_regression("
                ":watermark_type, control.get_watermark(:source_table_id), :value)"
            ),
            {
                "source_table_id": spec.source_table_id,
                "batch_id": batch_id,
                "value": value,
                "watermark_type": spec.watermark_type,
            },
        )
        return advance.fetchone() is not None


def _stage_watermark(
    pg: Engine, spec: Source, batch_id: int, value: str | None
) -> None:
    """Record the validated candidate for the current source task attempt."""
    with pg.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO control.ingest_watermark_candidate "
                "(batch_id, source_table_id, watermark_value) VALUES (:batch_id, :source_table_id, :value) "
                "ON CONFLICT (batch_id, source_table_id) DO UPDATE "
                "SET watermark_value = excluded.watermark_value"
            ),
            {
                "batch_id": batch_id,
                "source_table_id": spec.source_table_id,
                "value": value,
            },
        )


def _commit_watermarks(pg: Engine, sources: Sequence[Source], batch_id: int) -> None:
    """Commit eligible source checkpoints together after the batch passed validation."""
    with pg.begin() as conn:
        candidates = conn.execute(
            text(
                "SELECT source_table_id, watermark_value FROM control.ingest_watermark_candidate "
                "WHERE batch_id = :batch_id FOR UPDATE"
            ),
            {"batch_id": batch_id},
        )
        values = {source_id: value for source_id, value in candidates}
        for spec in sources:
            if (value := values.get(spec.source_table_id)) is not None:
                _advance_watermark(conn, spec, batch_id, value)
        conn.execute(
            text(
                "DELETE FROM control.ingest_watermark_candidate WHERE batch_id = :batch_id"
            ),
            {"batch_id": batch_id},
        )


def _lower_as(lower: str, watermark_type: str | None) -> Any:
    """Type a stored watermark so MySQL can compare it to its cursor column."""
    if watermark_type == "DATE":
        return date.fromisoformat(lower[:10])
    return datetime.fromisoformat(lower)


def _watermark_text(value: Any) -> str:
    """Format a cursor value the way control.watermark stores it."""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _pg_type(mysql_type: str) -> str:
    """Map a MySQL column type to its Postgres landing type."""
    return _MYSQL_TO_PG.get(mysql_type, "text")


def _column_types(mysql: Engine, spec: Source) -> dict[str, str]:
    """Read the source column types; raise when a contract column is absent."""
    with mysql.connect() as conn:
        found = {
            name: _pg_type(mysql_type)
            for name, mysql_type in conn.execute(
                text(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema = :schema AND table_name = :table"
                ),
                {"schema": spec.schema, "table": spec.table},
            ).fetchall()
        }
    missing = [c for c in spec.columns if c not in found]
    if missing:
        raise ValueError(
            f"{spec.schema}.{spec.table}: missing source columns {missing}"
        )
    return {column: found[column] for column in spec.columns}


def _ensure_bronze(pg: Engine, spec: Source, types: dict[str, str]) -> None:
    """Create the bronze table with its primary key; add new contract columns."""
    columns = ",\n    ".join(f"{name} {types[name]}" for name in spec.columns)
    primary_key = ", ".join(spec.pk)
    with pg.begin() as conn:
        conn.execute(
            text(
                f"CREATE TABLE IF NOT EXISTS bronze.{spec.target} (\n"
                f"    {columns},\n"
                "    _ingested_at timestamptz NOT NULL DEFAULT now(),\n"
                f"    PRIMARY KEY ({primary_key})\n"
                ")"
            )
        )
        existing = {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'bronze' AND table_name = :table"
                ),
                {"table": spec.target},
            )
        }
        for name in spec.columns:
            if name not in existing:
                conn.execute(
                    text(
                        f"ALTER TABLE bronze.{spec.target} "
                        f"ADD COLUMN {name} {types[name]}"
                    )
                )
        _ensure_bronze_primary_key(conn, spec)


def _ensure_bronze_primary_key(connection: Any, spec: Source) -> None:
    """Ensure the bronze key agrees with the contract used for upserts."""
    actual = tuple(
        connection.execute(
            text(
                "SELECT a.attname "
                "FROM pg_index i "
                "JOIN pg_class c ON c.oid = i.indrelid "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "JOIN unnest(i.indkey) WITH ORDINALITY AS k(attnum, position) ON TRUE "
                "JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum "
                "WHERE i.indisprimary AND n.nspname = 'bronze' "
                "AND c.relname = :table "
                "ORDER BY k.position"
            ),
            {"table": spec.target},
        ).scalars()
    )
    if not actual:
        primary_key = ", ".join(spec.pk)
        connection.execute(
            text(f"ALTER TABLE bronze.{spec.target} ADD PRIMARY KEY ({primary_key})")
        )
        return
    if actual != spec.pk:
        raise ValueError(
            f"bronze.{spec.target}: primary key {actual} does not match "
            f"contract key {spec.pk}"
        )


def _extract_mysql(
    mysql: Engine, spec: Source, lower: str | None, window: BackfillWindow | None = None
) -> tuple[Any, list[dict[str, Any]]]:
    """Return (cursor upper bound, rows); FULL loads ignore the watermark."""
    columns = ", ".join(f"`{c}`" for c in spec.columns)
    source = f"`{spec.schema}`.`{spec.table}`"
    with mysql.connect() as conn:
        if window is not None:
            rows = conn.execute(
                text(
                    f"SELECT {columns} FROM {source} WHERE `{spec.cursor}` >= :start AND `{spec.cursor}` < :end"
                ),
                {"start": window.start, "end": window.end_exclusive},
            ).mappings()
            return None, [dict(row) for row in rows]
        if spec.load_type != "INCREMENTAL":
            rows = conn.execute(text(f"SELECT {columns} FROM {source}")).mappings()
            return None, [dict(row) for row in rows]

        upper = conn.execute(
            text(f"SELECT MAX(`{spec.cursor}`) FROM {source}")
        ).scalar()
        if upper is None:
            return None, []

        where = f"`{spec.cursor}` <= :upper"
        params: dict[str, Any] = {"upper": upper}
        if lower is not None:
            where = f"`{spec.cursor}` >= :lower AND `{spec.cursor}` <= :upper"
            params["lower"] = _lower_as(lower, spec.watermark_type) - timedelta(
                days=spec.lookback_days
            )
        rows = conn.execute(
            text(f"SELECT {columns} FROM {source} WHERE {where}"), params
        ).mappings()
        return upper, [dict(row) for row in rows]


def _extract_mongo(
    mongo: Any, spec: Source, lower: str | None, window: BackfillWindow | None = None
) -> tuple[Any, list[dict[str, Any]]]:
    """Return (cursor upper bound, rows) from a collection; raw values stay strings."""
    collection = mongo.client[spec.schema][spec.table]
    projection = dict.fromkeys(spec.columns, 1)
    projection["_id"] = 0

    def _rows(documents: Any) -> list[dict[str, Any]]:
        return [{c: doc.get(c) for c in spec.columns} for doc in documents]

    if window is not None:
        predicate = {
            "$expr": {
                "$let": {
                    "vars": {
                        "cursor_date": {
                            "$convert": {
                                "input": f"${spec.cursor}",
                                "to": "date",
                                "onError": None,
                                "onNull": None,
                            }
                        }
                    },
                    "in": {
                        "$and": [
                            {
                                "$gte": [
                                    "$$cursor_date",
                                    datetime.combine(window.start, time.min, UTC),
                                ]
                            },
                            {
                                "$lt": [
                                    "$$cursor_date",
                                    datetime.combine(
                                        window.end_exclusive, time.min, UTC
                                    ),
                                ]
                            },
                        ]
                    },
                },
            },
        }
        return None, _rows(collection.find(predicate, projection))

    if spec.load_type != "INCREMENTAL":
        return None, _rows(collection.find({}, projection))

    last = list(
        collection.find({}, {spec.cursor: 1, "_id": 0}).sort(spec.cursor, -1).limit(1)
    )
    if not last or last[0].get(spec.cursor) is None:
        return None, []
    upper = last[0][spec.cursor]
    bounds: dict[str, Any] = {spec.cursor: {"$lte": upper}}
    if lower is not None:
        # Retain the source's timestamp separator, offset and fractional precision.
        first_date = date.fromisoformat(lower[:10]) - timedelta(days=spec.lookback_days)
        bounds[spec.cursor] = {
            "$gte": first_date.isoformat() + lower[10:],
            "$lte": upper,
        }
    return upper, _rows(collection.find(bounds, projection))


def _chunks[Item](rows: list[Item], size: int) -> Iterator[list[Item]]:
    """Yield insert-sized slices so one statement never carries a whole table."""
    for index in range(0, len(rows), size):
        yield rows[index : index + size]


def _validate_rows(spec: Source, rows: Sequence[dict[str, Any]]) -> None:
    """Reject repeated keys and values below contract bounds before any upsert."""
    seen = set()
    for row in rows:
        key = tuple(row.get(column) for column in spec.pk)
        if None in key:
            raise IngestValidationError(f"{spec.target}: null primary key")
        if key in seen:
            raise IngestValidationError(f"{spec.target}: duplicate primary key")
        seen.add(key)
        for column, minimum in spec.minimums:
            value = row.get(column)
            if value is None:
                continue
            try:
                number = Decimal(str(value))
            except InvalidOperation:
                continue  # staging owns uncastable values
            if not number.is_nan() and number < minimum:
                raise IngestValidationError(
                    f"{spec.target}.{column}: below contract minimum"
                )


def _write_bronze(
    pg: Engine,
    spec: Source,
    rows: list[dict[str, Any]],
    *,
    replace_snapshot: bool = True,
) -> int:
    """Apply changed rows and preserve full-snapshot membership atomically."""
    if spec.load_type == "FULL" and not rows:
        # an empty extract is a failed read, not a delete
        log.warning("%s: empty full extract; bronze left unchanged", spec.target)
        return 0
    column_list = ", ".join(spec.columns)
    placeholders = ", ".join(f":{c}" for c in spec.columns)
    target = f"bronze.{spec.target}"
    insert = f"INSERT INTO {target} AS landed ({column_list})"
    conflict = f" ON CONFLICT ({', '.join(spec.pk)})"
    updatable = [c for c in spec.columns if c not in spec.pk]
    if updatable:
        assignments = ", ".join(f"{c} = EXCLUDED.{c}" for c in updatable)
        before = ", ".join(f"landed.{c}" for c in updatable)
        after = ", ".join(f"EXCLUDED.{c}" for c in updatable)
        conflict += (
            f" DO UPDATE SET {assignments}, _ingested_at = now()"
            f" WHERE ROW({before}) IS DISTINCT FROM ROW({after})"
        )
    else:
        conflict += " DO NOTHING"
    with pg.begin() as conn:
        if spec.load_type == "FULL" and replace_snapshot:
            conn.execute(
                text(
                    f"CREATE TEMP TABLE fleet_full_input (LIKE {target} INCLUDING DEFAULTS "
                    "INCLUDING INDEXES) ON COMMIT DROP"
                )
            )
            stage = text(
                f"INSERT INTO pg_temp.fleet_full_input ({column_list}) VALUES ({placeholders})"
            )
            for chunk in _chunks(rows, CHUNK_SIZE):
                conn.execute(stage, chunk)
            conn.execute(text(f"LOCK TABLE {target} IN SHARE ROW EXCLUSIVE MODE"))
            same_key = " AND ".join(f"s.{c} = landed.{c}" for c in spec.pk)
            conn.execute(
                text(
                    f"DELETE FROM {target} AS landed WHERE NOT EXISTS "
                    f"(SELECT 1 FROM pg_temp.fleet_full_input AS s WHERE {same_key})"
                )
            )
            conn.execute(
                text(
                    f"{insert} SELECT {column_list} FROM pg_temp.fleet_full_input{conflict}"
                )
            )
            return len(rows)
        statement = text(f"{insert} VALUES ({placeholders}){conflict}")
        for chunk in _chunks(rows, CHUNK_SIZE):
            conn.execute(statement, chunk)
    return len(rows)


def _key_membership(columns: Sequence[str]) -> str:
    """Build a bound key predicate for single or composite contract keys."""
    return f"({', '.join(columns)}) IN :keys"


def _key_values(keys: Sequence[tuple[Any, ...]], columns: Sequence[str]) -> list[Any]:
    """Bind scalar single-column keys and row values for composite keys."""
    return [key[0] for key in keys] if len(columns) == 1 else list(keys)


def _missing_keys(
    spec: Source,
    landed: set[tuple[Any, ...]],
    source: Sequence[tuple[Any, ...]],
    count: int,
) -> set[tuple[Any, ...]]:
    """Require a complete, nonempty scan before treating absent keys as candidates."""
    if len(source) != count or any(None in key for key in source):
        raise DeleteSafetyError(f"{spec.target}: incomplete source key scan")
    source_keys = set(source)
    if len(source_keys) != count:
        raise IngestValidationError(
            f"{spec.target}: duplicate primary key in source key scan"
        )
    if not source:
        return set()
    return landed - source_keys


def _confirmed_missing_keys(
    mysql: Engine, mongo: Any, spec: Source, landed: set[tuple[Any, ...]]
) -> set[tuple[Any, ...]]:
    """Compare all source keys and corroborate absences independently of the cursor."""
    if spec.system == "mysql":
        source = f"`{spec.schema}`.`{spec.table}`"
        columns = [f"`{column}`" for column in spec.pk]
        with (
            mysql.connect().execution_options(
                isolation_level="REPEATABLE READ"
            ) as conn,
            conn.begin(),
        ):
            count = conn.execute(text(f"SELECT COUNT(*) FROM {source}")).scalar_one()
            keys = conn.execute(text(f"SELECT {', '.join(columns)} FROM {source}"))
            missing = _missing_keys(spec, landed, [tuple(key) for key in keys], count)
            lookup = text(
                f"SELECT 1 FROM {source} WHERE {_key_membership(columns)} LIMIT 1"
            ).bindparams(bindparam("keys", expanding=True))
            for chunk in _chunks(list(missing), CHUNK_SIZE):
                if conn.execute(lookup, {"keys": _key_values(chunk, columns)}).first():
                    raise DeleteSafetyError(
                        f"{spec.target}: contradictory source key scan"
                    )
        return missing

    collection = mongo.client[spec.schema][spec.table].with_options(
        read_preference=ReadPreference.PRIMARY
    )
    projection = dict.fromkeys(spec.pk, 1)
    if "_id" not in spec.pk:
        projection["_id"] = 0
    count = collection.count_documents({})
    with collection.find({}, projection) as docs:
        source_keys = [tuple(doc.get(column) for column in spec.pk) for doc in docs]
    missing = _missing_keys(spec, landed, source_keys, count)
    if collection.count_documents({}) != count:
        raise DeleteSafetyError(f"{spec.target}: source count changed during key scan")
    for chunk in _chunks(list(missing), CHUNK_SIZE):
        if len(spec.pk) == 1:
            predicate = {spec.pk[0]: {"$in": _key_values(chunk, spec.pk)}}
        else:
            predicate = {"$or": [dict(zip(spec.pk, key, strict=True)) for key in chunk]}
        if collection.find_one(predicate, projection) is not None:
            raise DeleteSafetyError(f"{spec.target}: contradictory source key scan")
    return missing


def _apply_source_deletions(
    pg: Engine, batch_id: int, candidates: Sequence[tuple[Source, set[tuple[Any, ...]]]]
) -> int:
    """Apply all confirmed deletes and append key-only evidence atomically."""
    try:
        limit = Decimal(os.environ.get("INGEST_MAX_DELETE_PCT", "5"))
    except InvalidOperation as error:
        raise ValueError("INGEST_MAX_DELETE_PCT must be between 0 and 100") from error
    if not limit.is_finite() or not 0 <= limit <= 100:
        raise ValueError("INGEST_MAX_DELETE_PCT must be between 0 and 100")
    removed = 0
    with pg.begin() as conn:
        conn.execute(
            text(
                "SELECT pg_advisory_xact_lock(hashtextextended('fleet_source_deletions', 0))"
            )
        )
        plans = []
        for spec, keys in sorted(candidates, key=lambda item: item[0].target):
            if not keys:
                continue
            target = f"bronze.{spec.target}"
            conn.execute(text(f"LOCK TABLE {target} IN SHARE ROW EXCLUSIVE MODE"))
            before = conn.execute(text(f"SELECT COUNT(*) FROM {target}")).scalar_one()
            predicate = _key_membership(spec.pk)
            count = text(f"SELECT COUNT(*) FROM {target} WHERE {predicate}").bindparams(
                bindparam("keys", expanding=True)
            )
            key_batches = [
                _key_values(chunk, spec.pk) for chunk in _chunks(list(keys), CHUNK_SIZE)
            ]
            pending = sum(
                conn.execute(count, {"keys": batch}).scalar_one()
                for batch in key_batches
            )
            if pending * 100 > limit * before:
                raise DeleteSafetyError(
                    f"{spec.target}: delete limit exceeded ({pending}/{before})"
                )
            plans.append((spec, key_batches))

        for spec, key_batches in plans:
            target = f"bronze.{spec.target}"
            delete = text(
                f"WITH removed AS (DELETE FROM {target} "
                f"WHERE {_key_membership(spec.pk)} RETURNING {', '.join(spec.pk)}) "
                "INSERT INTO audit.source_key_deletions (batch_id, landing_table, business_key) "
                "SELECT :batch_id, :table, to_jsonb(removed) FROM removed"
            ).bindparams(bindparam("keys", expanding=True))
            for keys in key_batches:
                removed += conn.execute(
                    delete,
                    {
                        "batch_id": batch_id,
                        "table": spec.target,
                        "keys": keys,
                    },
                ).rowcount
    return removed


def _finalize_ingestion(
    pg: Engine, mysql: Engine, mongo: Any, sources: Sequence[Source], batch_id: int
) -> int:
    """Reconcile keys and commit checkpoints only after all source tasks succeed."""
    candidates = []
    with pg.connect() as conn:
        tasks = conn.execute(
            text(
                "SELECT DISTINCT ON (task_id) task_id, status, rows_processed "
                "FROM audit.task_run_log WHERE batch_id = :batch_id "
                "ORDER BY task_id, task_log_id DESC"
            ),
            {"batch_id": batch_id},
        )
        extracted = {
            task: rows for task, status, rows in tasks if status == "SUCCEEDED"
        }
        for spec in sources:
            task = f"ingest_{spec.target}"
            if task not in extracted:
                raise DeleteSafetyError(
                    f"{spec.target}: successful extract required before deletion"
                )
            if not extracted[task] and spec.load_type == "FULL":
                continue
            rows = conn.execute(
                text(f"SELECT {', '.join(spec.pk)} FROM bronze.{spec.target}")
            )
            landed = {tuple(row) for row in rows}
            candidates.append(
                (spec, _confirmed_missing_keys(mysql, mongo, spec, landed))
            )
    removed = _apply_source_deletions(pg, batch_id, candidates)
    _commit_watermarks(pg, sources, batch_id)
    log.info("batch %s removed %s confirmed source keys", batch_id, removed)
    for spec in sources:
        _log_recon(
            pg,
            mysql,
            mongo,
            batch_id,
            spec,
            extracted[f"ingest_{spec.target}"],
            _watermark(pg, spec),
        )
    return removed


def _count_bronze(pg: Engine, spec: Source) -> int:
    """Rows currently in the bronze table."""
    with pg.connect() as conn:
        return int(
            conn.execute(
                text(f"SELECT COUNT(*) FROM bronze.{spec.target}")
            ).scalar_one()
        )


def _count_mysql(mysql: Engine, spec: Source) -> int:
    """Rows currently in the source table."""
    with mysql.connect() as conn:
        return int(
            conn.execute(
                text(f"SELECT COUNT(*) FROM `{spec.schema}`.`{spec.table}`")
            ).scalar_one()
        )


def _log_recon(
    pg: Engine,
    mysql: Engine,
    mongo: Any,
    batch_id: int,
    spec: Source,
    extracted: int,
    watermark: str | None,
) -> None:
    """Report one completed key and payload scan, or record an incomplete scan."""
    try:
        if spec.system == "mysql":
            columns = ", ".join(f"`{c}`" for c in spec.columns)
            query = text(f"SELECT {columns} FROM `{spec.schema}`.`{spec.table}`")
            with mysql.connect() as conn:
                rows = (
                    conn.execution_options(yield_per=CHUNK_SIZE)
                    .execute(query)
                    .mappings()
                )
                source = inventory(rows, spec.columns, spec.pk)
        else:
            collection = mongo.client[spec.schema][spec.table]
            projection = dict.fromkeys(spec.columns, 1)
            projection["_id"] = 0
            with collection.find({}, projection) as documents:
                source = inventory(documents, spec.columns, spec.pk)
        with pg.connect() as conn:
            query = text(f"SELECT {', '.join(spec.columns)} FROM bronze.{spec.target}")
            rows = (
                conn.execution_options(yield_per=CHUNK_SIZE).execute(query).mappings()
            )
            bronze = inventory(rows, spec.columns, spec.pk)
        comparison = compare(source, bronze)
    except (SQLAlchemyError, PyMongoError, TypeError, ValueError, OSError) as error:
        audit.log_error(
            component="INGESTION",
            layer="bronze",
            batch_id=batch_id,
            error_code="RECON_SCAN_INCOMPLETE",
            error_message=f"{spec.target}: incomplete content scan ({type(error).__name__})",
            target=pg,
        )
        return

    comparison["message"] += f", extracted={extracted}, watermark={watermark or '-'}"
    audit.log_reconciliation(
        batch_id,
        [
            {
                "source_system": spec.system,
                "source_object": f"{spec.schema}.{spec.table}",
                "target_layer": "bronze",
                "target_object": spec.target,
                "tolerance_pct": 0,
                **comparison,
            }
        ],
        target=pg,
    )


def _ingest_one(
    pg: Engine,
    mysql: Engine,
    mongo: Any,
    spec: Source,
    batch_id: int,
    run_id: str,
    dag_id: str = DAG_ID,
    *,
    window: BackfillWindow | None = None,
) -> Stats:
    """Extract one source into bronze and write its control/audit rows."""
    with audit.task_run(
        batch_id, dag_id, run_id, f"ingest_{spec.target}", layer="bronze"
    ) as task:
        lower = _watermark(pg, spec)
        if spec.system == "mysql":
            upper, rows = _extract_mysql(mysql, spec, lower, window)
            types = _column_types(mysql, spec)
            source_rows = _count_mysql(mysql, spec)
        else:
            upper, rows = _extract_mongo(mongo, spec, lower, window)
            types = {column: "text" for column in spec.columns}
            source_rows = int(mongo.client[spec.schema][spec.table].count_documents({}))

        if spec.load_type == "FULL" and len(rows) != source_rows:
            raise DeleteSafetyError(f"{spec.target}: incomplete full extract")
        _validate_rows(spec, rows)
        _ensure_bronze(pg, spec, types)
        if not source_rows and _count_bronze(pg, spec):
            raise DeleteSafetyError(
                f"{spec.target}: source is empty with existing landed rows"
            )
        extracted = _write_bronze(pg, spec, rows, replace_snapshot=False)
        del rows

        if spec.load_type == "INCREMENTAL" and window is None:
            _stage_watermark(
                pg,
                spec,
                batch_id,
                _watermark_text(upper) if upper is not None else None,
            )

        bronze_rows = _count_bronze(pg, spec)
        task.rows_processed = extracted

    return Stats(
        table=spec.target,
        mode=spec.load_type,
        extracted=extracted,
        source_rows=source_rows,
        bronze_rows=bronze_rows,
        watermark=lower,
    )


def _databricks_status() -> str:
    """Read-only ping; reported but never able to fail the batch."""
    try:
        with (
            closing(open_databricks_connection()) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as error:  # noqa: BLE001 - diagnostic only
        return f"failed ({type(error).__name__})"
    return "ok"


def _report(pg: Engine, batch_id: int, stats: list[Stats]) -> None:
    """Print per-table results plus what landed in audit and control."""
    for item in stats:
        log.info(
            "%-30s %-11s extracted=%-7d source=%-7d bronze=%-7d watermark=%s",
            item.table,
            item.mode,
            item.extracted,
            item.source_rows,
            item.bronze_rows,
            item.watermark or "-",
        )

    with pg.connect() as conn:
        tasks = conn.execute(
            text(
                "SELECT status, count(*) FROM audit.task_run_log "
                "WHERE batch_id = :batch_id GROUP BY status ORDER BY status"
            ),
            {"batch_id": batch_id},
        ).fetchall()
        recon = conn.execute(
            text(
                "SELECT status, count(*) FROM audit.reconciliation_results "
                "WHERE batch_id = :batch_id GROUP BY status ORDER BY status"
            ),
            {"batch_id": batch_id},
        ).fetchall()
        events = conn.execute(
            text(
                "SELECT event_type FROM audit.pipeline_run_log "
                "WHERE batch_id = :batch_id ORDER BY log_id"
            ),
            {"batch_id": batch_id},
        ).scalars()
        watermarks = conn.execute(
            text(
                "SELECT s.target_table, w.watermark_value "
                "FROM control.watermark w "
                "JOIN control.source_table s USING (source_table_id) "
                "ORDER BY s.target_table"
            )
        ).fetchall()

    for status, count in tasks:
        log.info("audit.task_run_log %s: %s", status, count)
    for status, count in recon:
        log.info("audit.reconciliation_results %s: %s", status, count)
    for event in events:
        log.info("audit.pipeline_run_log: %s", event)
    for table, value in watermarks:
        log.info("control.watermark %s = %s", table, value)
    log.info("databricks connectivity: %s", _databricks_status())


def _arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse optional Airflow context and an optional contract-table filter."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("mysql", "mongo"))
    parser.add_argument("--table")
    parser.add_argument("--from", dest="start", type=_iso_day)
    parser.add_argument("--to", dest="end", type=_iso_day)
    parser.add_argument("--batch-id", type=int)
    parser.add_argument("--finalize-batch", action="store_true")
    parser.add_argument("--airflow-dag-id", default=DAG_ID)
    parser.add_argument("--airflow-run-id")
    args = parser.parse_args(argv)
    args.window = None
    if args.start is not None or args.end is not None:
        if not args.table or args.start is None or args.end is None:
            parser.error("backfill requires --table, --from and --to")
        if not args.start <= args.end < date.max:
            parser.error(
                f"backfill dates must be ordered and the end date must precede {date.max}"
            )
        if args.batch_id is not None or args.finalize_batch:
            parser.error("backfill opens its own batch")
        args.window = BackfillWindow(args.start, args.end)
    if args.table and not args.source and args.window is None:
        parser.error("--table requires --source")
    if args.batch_id is not None and args.batch_id <= 0:
        parser.error("--batch-id must be positive")
    if args.finalize_batch and (args.batch_id is None or args.source):
        parser.error("--finalize-batch requires --batch-id without a source filter")
    return args


def _iso_day(value: str) -> date:
    """Parse a calendar date written as YYYY-MM-DD."""
    try:
        day = date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("use a date in YYYY-MM-DD format") from error
    if day.isoformat() != value:
        raise argparse.ArgumentTypeError("use a date in YYYY-MM-DD format")
    return day


def _selected_contracts(
    contracts: list[dict[str, Any]], source: str | None, table: str | None
) -> list[dict[str, Any]]:
    """Return contracts selected for a source and optional table invocation."""
    systems = {"mysql": "mysql", "mongo": "mongodb"}
    selected = contracts
    if source is not None:
        selected = [
            contract
            for contract in selected
            if contract["source"].split(".", 1)[0] == systems[source]
        ]
    if table is not None:
        selected = [
            contract
            for contract in selected
            if contract["source"].rsplit(".", 1)[1] == table
            or contract.get("landing_table", "").rsplit(".", 1)[-1] == table
        ]
    if not selected:
        selection = f"{source or 'all'}.{table or 'all'}"
        raise ValueError(f"no contract matches {selection}")
    return selected


def _is_backfill_contract(contract: dict[str, Any]) -> bool:
    """Allow bounded reads only on an incremental date or timestamp cursor."""
    extraction = contract["extraction"]
    return extraction.get("mode") == "incremental" and any(
        column["name"] == extraction.get("cursor")
        and (column.get("staged_type") or column.get("type")) in {"date", "timestamp"}
        for column in contract["columns"]
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run one full ingestion pass; 0 on success, 1 on a failed batch."""
    args = _arguments(argv)
    contracts = [read_contract(path) for path in sorted(CONTRACTS_DIR.glob("*.yml"))]
    if not contracts:
        log.error("no contracts found in %s", CONTRACTS_DIR)
        return 1

    try:
        contracts = _selected_contracts(contracts, args.source, args.table)
    except ValueError as error:
        log.error("ingestion selection failed (%s)", type(error).__name__)
        return 1
    window = args.window
    if window is not None and (
        len(contracts) != 1 or not _is_backfill_contract(contracts[0])
    ):
        log.error(
            "backfill requires one unambiguous table with a date or timestamp cursor"
        )
        return 1

    pg = get_postgres_engine()
    mysql_only = window is not None and contracts[0]["source"].startswith("mysql.")
    mysql = get_mysql_engine() if window is None or mysql_only else None
    mongo = get_mongo_db() if window is None or not mysql_only else None
    log.info("postgres %s:%s/%s", pg.url.host, pg.url.port, pg.url.database)

    sources = _ensure_registry(pg, contracts, args.airflow_dag_id)
    run_id = args.airflow_run_id or f"manual__{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}"
    if window is not None:
        run_id = (
            f"backfill__{sources[0].target}__{window.start}__{window.end}__{run_id}"
        )
    owns_batch = args.batch_id is None
    batch_id = args.batch_id or _start_batch(pg, run_id, args.airflow_dag_id)
    log.info("batch %s started (run %s)", batch_id, run_id)

    stats: list[Stats] = []
    try:
        if window is not None:
            (spec,) = sources
            result = _ingest_one(
                pg,
                mysql,
                mongo,
                spec,
                batch_id,
                run_id,
                args.airflow_dag_id,
                window=window,
            )
            _log_recon(
                pg, mysql, mongo, batch_id, spec, result.extracted, result.watermark
            )
        elif not args.finalize_batch:
            for spec in sources:
                stats.append(
                    _ingest_one(
                        pg, mysql, mongo, spec, batch_id, run_id, args.airflow_dag_id
                    )
                )
        if window is None and (owns_batch or args.finalize_batch):
            removed = _finalize_ingestion(pg, mysql, mongo, sources, batch_id)
            if stats:
                stats = [
                    replace(
                        result,
                        bronze_rows=_count_bronze(pg, spec)
                        if removed
                        else result.bronze_rows,
                        watermark=_watermark(pg, spec),
                    )
                    for result, spec in zip(stats, sources, strict=True)
                ]
        if owns_batch:
            _finish_batch(pg, batch_id, "SUCCEEDED")
        if stats:
            _report(pg, batch_id, stats)
        log.info("batch %s SUCCEEDED", batch_id)
        return 0
    except (OSError, PyMongoError, SQLAlchemyError, TypeError, ValueError) as error:
        message = (
            str(error)
            if isinstance(error, (DeleteSafetyError, IngestValidationError))
            else audit.error_summary(error, "ingestion")
        )
        log.error("%s", message)
        audit.log_error(
            component="INGESTION",
            layer="bronze",
            batch_id=batch_id,
            airflow_dag_id=args.airflow_dag_id,
            task_id="ingest_bronze",
            error_message=message,
        )
        if owns_batch:
            _finish_batch(pg, batch_id, "FAILED", message)
        return 2 if isinstance(error, IngestValidationError) else 1
    finally:
        if mongo is not None:
            mongo.client.close()
        pg.dispose()
        if mysql is not None:
            mysql.dispose()


if __name__ == "__main__":
    sys.exit(main())
