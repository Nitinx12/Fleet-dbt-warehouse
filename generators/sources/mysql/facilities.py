"""facilities source: one table only; no scenario knowledge."""

from __future__ import annotations

from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "facilities"
KEY = "facility_id"
KEY_COLS = [KEY]
COLUMNS = [
    "facility_id",
    "facility_name",
    "facility_type",
    "city",
    "state",
    "latitude",
    "longitude",
    "dock_doors",
    "operating_hours",
    "loaded_at",
]
FACILITY_TYPES = ("Cross-Dock", "Distribution Center", "Terminal", "Warehouse")
ID_PREFIX = "FAC"
ID_WIDTH = 5
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(conn: Connection) -> str | None:
    """Current MAX(facility_id)."""
    return _base.max_id(conn, TABLE, KEY)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All facility ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid facility."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns of one facility."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one facility."""
    return _base.delete_row(conn, TABLE, {KEY: key})
