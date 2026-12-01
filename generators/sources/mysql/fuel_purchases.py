"""fuel_purchases source (incremental, cursor purchase_date); one table only."""

from __future__ import annotations

from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "fuel_purchases"
KEY = "fuel_purchase_id"
KEY_COLS = [KEY]
COLUMNS = [
    "fuel_purchase_id",
    "trip_id",
    "truck_id",
    "driver_id",
    "purchase_date",
    "location_city",
    "location_state",
    "gallons",
    "price_per_gallon",
    "total_cost",
    "fuel_card_number",
    "loaded_at",
]
CURSOR = "purchase_date"
ID_PREFIX = "FUEL"
ID_WIDTH = 8
LOADED_AT = "1970-01-01T00:00:00Z"
# fuel_card_number is PII: generated values are obviously fake; masked in silver; never synced


def max_id(conn: Connection) -> str | None:
    """Current MAX(fuel_purchase_id)."""
    return _base.max_id(conn, TABLE, KEY)


def max_cursor(conn: Connection) -> Any:
    """Current MAX(purchase_date)."""
    return _base.max_cursor(conn, TABLE, CURSOR)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All fuel purchase ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid fuel purchase; total_cost = gallons * price."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns; cursor moves only if `purchase_date` is passed."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one fuel purchase."""
    return _base.delete_row(conn, TABLE, {KEY: key})
