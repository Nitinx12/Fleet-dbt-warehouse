"""trailers source: one table only; no scenario knowledge; VIN obviously fake."""

from __future__ import annotations

from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "trailers"
KEY = "trailer_id"
KEY_COLS = [KEY]
COLUMNS = [
    "trailer_id",
    "trailer_number",
    "trailer_type",
    "length_feet",
    "model_year",
    "vin",
    "acquisition_date",
    "status",
    "current_location",
    "loaded_at",
]
TRAILER_TYPES = ("Dry Van", "Refrigerated")
STATUSES = ("Active", "Inactive", "Maintenance")
ID_PREFIX = "TRL"
ID_WIDTH = 5
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(conn: Connection) -> str | None:
    """Current MAX(trailer_id)."""
    return _base.max_id(conn, TABLE, KEY)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All trailer ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid trailer."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns of one trailer."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one trailer."""
    return _base.delete_row(conn, TABLE, {KEY: key})
