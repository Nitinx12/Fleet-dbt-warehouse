"""drivers source: one table only; no scenario knowledge; PII values are obviously fake."""

from __future__ import annotations

from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "drivers"
KEY = "driver_id"
KEY_COLS = [KEY]
COLUMNS = [
    "driver_id",
    "first_name",
    "last_name",
    "hire_date",
    "termination_date",
    "license_number",
    "license_state",
    "date_of_birth",
    "home_terminal",
    "employment_status",
    "cdl_class",
    "years_experience",
    "loaded_at",
]
EMPLOYMENT_STATUSES = ("Active", "Terminated")
CDL_CLASSES = ("A", "B", "C")
ID_PREFIX = "DRV"
ID_WIDTH = 5
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(conn: Connection) -> str | None:
    """Current MAX(driver_id)."""
    return _base.max_id(conn, TABLE, KEY)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All driver ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid driver (fake license_number)."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns of one driver."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one driver."""
    return _base.delete_row(conn, TABLE, {KEY: key})
