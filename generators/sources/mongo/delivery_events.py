"""delivery_events source (Mongo, incremental cursor scheduled_datetime); strings only."""

from __future__ import annotations

from typing import Any

from pymongo.database import Database

from generators.core.changes import Change
from generators.sources.mongo import _base

COLLECTION = "delivery_events"
TABLE = "mongo__delivery_events"
KEY = "event_id"
CURSOR = "scheduled_datetime"
EVENT_TYPES = ("Pickup", "Delivery")
FIELDS = [
    "event_id",
    "load_id",
    "trip_id",
    "event_type",
    "facility_id",
    "scheduled_datetime",
    "actual_datetime",
    "detention_minutes",
    "on_time_flag",
    "location_city",
    "location_state",
    "loaded_at",
]
ID_PREFIX = "EVT"
ID_WIDTH = 8
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(db: Database) -> str | None:
    """Current max event_id."""
    return _base.max_id(_base.collection(db, COLLECTION), KEY)


def max_cursor(db: Database) -> str | None:
    """Current max scheduled_datetime (string)."""
    return _base.max_cursor(_base.collection(db, COLLECTION), CURSOR)


def count(db: Database) -> int:
    """Document count."""
    return _base.count(_base.collection(db, COLLECTION))


def all_keys(db: Database) -> list[str]:
    """All event ids sorted."""
    return _base.all_keys(_base.collection(db, COLLECTION), KEY)


def insert(db: Database, doc: dict[str, Any]) -> Change:
    """Insert one event; all values written as strings."""
    return _base.insert_doc(_base.collection(db, COLLECTION), doc, KEY, COLLECTION)


def update(db: Database, key: str, fields: dict[str, Any]) -> Change:
    """Update fields; all values written as strings."""
    return _base.update_doc(
        _base.collection(db, COLLECTION), KEY, key, fields, COLLECTION
    )


def delete(db: Database, key: str) -> Change:
    """Delete one event."""
    return _base.delete_doc(_base.collection(db, COLLECTION), KEY, key, COLLECTION)
