"""maintenance_records source (Mongo, full_replace); strings only."""

from __future__ import annotations

from typing import Any

from pymongo.database import Database

from generators.core.changes import Change
from generators.sources.mongo import _base

COLLECTION = "maintenance_records"
TABLE = "mongo__maintenance_records"
KEY = "maintenance_id"
MAINTENANCE_TYPES = (
    "Brake",
    "Engine",
    "Inspection",
    "Preventive",
    "Repair",
    "Tire",
    "Transmission",
)
FIELDS = [
    "maintenance_id",
    "truck_id",
    "maintenance_date",
    "maintenance_type",
    "odometer_reading",
    "labor_hours",
    "labor_cost",
    "parts_cost",
    "total_cost",
    "facility_location",
    "downtime_hours",
    "service_description",
    "loaded_at",
]
ID_PREFIX = "MAINT"
ID_WIDTH = 8
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(db: Database) -> str | None:
    """Current max maintenance_id."""
    return _base.max_id(_base.collection(db, COLLECTION), KEY)


def count(db: Database) -> int:
    """Document count."""
    return _base.count(_base.collection(db, COLLECTION))


def all_keys(db: Database) -> list[str]:
    """All maintenance ids sorted."""
    return _base.all_keys(_base.collection(db, COLLECTION), KEY)


def insert(db: Database, doc: dict[str, Any]) -> Change:
    """Insert one record; all values written as strings; total=labor+parts."""
    return _base.insert_doc(_base.collection(db, COLLECTION), doc, KEY, COLLECTION)


def update(db: Database, key: str, fields: dict[str, Any]) -> Change:
    """Update fields; all values written as strings."""
    return _base.update_doc(
        _base.collection(db, COLLECTION), KEY, key, fields, COLLECTION
    )


def delete(db: Database, key: str) -> Change:
    """Delete one record."""
    return _base.delete_doc(_base.collection(db, COLLECTION), KEY, key, COLLECTION)
