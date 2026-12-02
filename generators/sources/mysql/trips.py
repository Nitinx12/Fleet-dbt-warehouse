"""trips source (incremental, cursor dispatch_date); one table only."""

from __future__ import annotations

from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "trips"
KEY = "trip_id"
KEY_COLS = [KEY]
COLUMNS = [
    "trip_id",
    "load_id",
    "driver_id",
    "truck_id",
    "trailer_id",
    "dispatch_date",
    "actual_distance_miles",
    "actual_duration_hours",
    "fuel_gallons_used",
    "average_mpg",
    "idle_time_hours",
    "trip_status",
    "loaded_at",
]
CURSOR = "dispatch_date"
TRIP_STATUSES = ("Completed", "In Transit", "Planned", "Cancelled")
ID_PREFIX = "TRIP"
ID_WIDTH = 8
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(conn: Connection) -> str | None:
    """Current MAX(trip_id)."""
    return _base.max_id(conn, TABLE, KEY)


def max_cursor(conn: Connection) -> Any:
    """Current MAX(dispatch_date)."""
    return _base.max_cursor(conn, TABLE, CURSOR)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All trip ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid trip (references must exist); consistent mpg/idle."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns; cursor moves only if `dispatch_date` is passed."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one trip."""
    return _base.delete_row(conn, TABLE, {KEY: key})
