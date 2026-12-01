"""Shared Mongo one-collection helpers; all values written as strings."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pymongo.collection import Collection
from pymongo.database import Database

from generators.core.changes import Change, delete, insert, update


def _stringify(value: Any) -> Any:
    """Mongo source stores everything as strings; keep _id untouched."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    return str(value)


def _stringify_doc(doc: dict[str, Any]) -> dict[str, Any]:
    """Stringify all fields except _id."""
    out = {}
    for k, v in doc.items():
        if k == "_id":
            out[k] = v
        else:
            out[k] = _stringify(v)
    return out


def collection(db: Database, name: str) -> Collection:
    """Return a collection."""
    return db[name]


def fetch_one(coll: Collection, key_field: str, key: Any) -> dict[str, Any] | None:
    """Read one document (no _id)."""
    doc = coll.find_one({key_field: key}, {"_id": 0})
    return dict(doc) if doc else None


def insert_doc(
    coll: Collection, doc: dict[str, Any], key_field: str, table: str
) -> Change:
    """Insert one document with string values."""
    payload = _stringify_doc(doc)
    coll.insert_one(dict(payload))
    stored = fetch_one(coll, key_field, payload.get(key_field))
    after = (
        stored
        if stored is not None
        else {k: v for k, v in payload.items() if k != "_id"}
    )
    return insert(table, {key_field: payload.get(key_field)}, after)


def update_doc(
    coll: Collection, key_field: str, key: Any, fields: dict[str, Any], table: str
) -> Change:
    """$set stringified fields; return update change with before/after."""
    before = fetch_one(coll, key_field, key)
    if before is None:
        raise ValueError(f"{table} document not found for {key_field}={key!r}")
    set_fields = {k: _stringify(v) for k, v in fields.items() if k != key_field}
    if set_fields:
        coll.update_one({key_field: key}, {"$set": set_fields})
    after = fetch_one(coll, key_field, key) or before
    return update(table, {key_field: key}, before, after)


def delete_doc(coll: Collection, key_field: str, key: Any, table: str) -> Change:
    """Delete one document; return delete change with before snapshot."""
    before = fetch_one(coll, key_field, key)
    if before is None:
        raise ValueError(f"{table} document not found for {key_field}={key!r}")
    coll.delete_one({key_field: key})
    return delete(table, {key_field: key}, before)


def max_id(coll: Collection, key_field: str) -> str | None:
    """Lexicographically-last key (ids sort numerically by zero-padded suffix)."""
    doc = coll.find_one({}, {key_field: 1, "_id": 0}, sort=[(key_field, -1)])
    return None if not doc else str(doc.get(key_field))


def max_cursor(coll: Collection, cursor: str) -> str | None:
    """Current max cursor value (strings sort chronologically in ISO form)."""
    doc = coll.find_one({}, {cursor: 1, "_id": 0}, sort=[(cursor, -1)])
    return (
        None if not doc else (None if doc.get(cursor) is None else str(doc.get(cursor)))
    )


def count(coll: Collection) -> int:
    """Document count."""
    return int(coll.count_documents({}))


def all_keys(coll: Collection, key_field: str) -> list[str]:
    """All key values sorted."""
    return sorted(
        str(d.get(key_field))
        for d in coll.find({}, {key_field: 1, "_id": 0})
        if d.get(key_field) is not None
    )
