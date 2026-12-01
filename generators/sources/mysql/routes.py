"""routes source: one table only; no scenario knowledge."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "routes"
KEY = "route_id"
KEY_COLS = [KEY]
COLUMNS = [
    "route_id",
    "origin_city",
    "origin_state",
    "destination_city",
    "destination_state",
    "typical_distance_miles",
    "base_rate_per_mile",
    "fuel_surcharge_rate",
    "typical_transit_days",
    "loaded_at",
]
ID_PREFIX = "RTE"
ID_WIDTH = 5
LOADED_AT = "1970-01-01T00:00:00Z"
# money is Decimal, never float
Money = Decimal


def max_id(conn: Connection) -> str | None:
    """Current MAX(route_id)."""
    return _base.max_id(conn, TABLE, KEY)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All route ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid route."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns of one route."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one route."""
    return _base.delete_row(conn, TABLE, {KEY: key})
