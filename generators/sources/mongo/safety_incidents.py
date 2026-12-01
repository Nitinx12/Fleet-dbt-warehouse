"""safety_incidents source (Mongo, full_replace); strings only; description bronze-only."""

from __future__ import annotations

from typing import Any

from pymongo.database import Database

from generators.core.changes import Change
from generators.sources.mongo import _base

COLLECTION = "safety_incidents"
TABLE = "mongo__safety_incidents"
KEY = "incident_id"
INCIDENT_TYPES = (
    "Accident",
    "Customer Complaint",
    "DOT Violation",
    "Equipment Damage",
    "Moving Violation",
)
FIELDS = [
    "incident_id",
    "trip_id",
    "truck_id",
    "driver_id",
    "incident_date",
    "incident_type",
    "location_city",
    "location_state",
    "at_fault_flag",
    "injury_flag",
    "vehicle_damage_cost",
    "cargo_damage_cost",
    "claim_amount",
    "preventable_flag",
    "description",
    "loaded_at",
]
ID_PREFIX = "INC"
ID_WIDTH = 5
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(db: Database) -> str | None:
    """Current max incident_id."""
    return _base.max_id(_base.collection(db, COLLECTION), KEY)


def count(db: Database) -> int:
    """Document count."""
    return _base.count(_base.collection(db, COLLECTION))


def all_keys(db: Database) -> list[str]:
    """All incident ids sorted."""
    return _base.all_keys(_base.collection(db, COLLECTION), KEY)


def insert(db: Database, doc: dict[str, Any]) -> Change:
    """Insert one record; all values written as strings."""
    return _base.insert_doc(_base.collection(db, COLLECTION), doc, KEY, COLLECTION)


def update(db: Database, key: str, fields: dict[str, Any]) -> Change:
    """Update fields; all values written as strings."""
    return _base.update_doc(
        _base.collection(db, COLLECTION), KEY, key, fields, COLLECTION
    )


def delete(db: Database, key: str) -> Change:
    """Delete one record."""
    return _base.delete_doc(_base.collection(db, COLLECTION), KEY, key, COLLECTION)
