"""trucks source: one table only; no scenario knowledge; VIN obviously fake."""

from __future__ import annotations

from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "trucks"
KEY = "truck_id"
KEY_COLS = [KEY]
COLUMNS = [
    "truck_id",
    "unit_number",
    "make",
    "model_year",
    "vin",
    "acquisition_date",
    "acquisition_mileage",
    "fuel_type",
    "tank_capacity_gallons",
    "status",
    "home_terminal",
    "loaded_at",
]
STATUSES = ("Active", "Maintenance", "Inactive")
FUEL_TYPES = ("Diesel",)
ID_PREFIX = "TRK"
ID_WIDTH = 5
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(conn: Connection) -> str | None:
    """Current MAX(truck_id)."""
    return _base.max_id(conn, TABLE, KEY)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All truck ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid truck."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns of one truck."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one truck."""
    return _base.delete_row(conn, TABLE, {KEY: key})
