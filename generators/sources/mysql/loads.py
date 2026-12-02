"""loads source (incremental, cursor load_date); one table only."""

from __future__ import annotations

from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "loads"
KEY = "load_id"
KEY_COLS = [KEY]
COLUMNS = [
    "load_id",
    "customer_id",
    "route_id",
    "load_date",
    "load_type",
    "weight_lbs",
    "pieces",
    "revenue",
    "fuel_surcharge",
    "accessorial_charges",
    "load_status",
    "booking_type",
    "loaded_at",
]
CURSOR = "load_date"
LOAD_TYPES = ("Dry Van", "Refrigerated", "Flatbed", "Tanker")
LOAD_STATUSES = ("Completed", "In Transit", "Delivered", "Cancelled", "Booked")
BOOKING_TYPES = ("Dedicated", "Contract", "Spot")
ID_PREFIX = "LOAD"
ID_WIDTH = 8
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(conn: Connection) -> str | None:
    """Current MAX(load_id)."""
    return _base.max_id(conn, TABLE, KEY)


def max_cursor(conn: Connection) -> Any:
    """Current MAX(load_date)."""
    return _base.max_cursor(conn, TABLE, CURSOR)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All load ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid load (customer/route must exist)."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns; cursor moves only if `load_date` is passed."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one load."""
    return _base.delete_row(conn, TABLE, {KEY: key})
