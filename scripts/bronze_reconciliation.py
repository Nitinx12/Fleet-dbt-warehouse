"""Compare contract keys and row checksums without retaining source payloads."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any


def _canonical(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(UTC).replace(tzinfo=None)
        return ["timestamp", value.isoformat(timespec="microseconds")]
    if isinstance(value, date):
        return ["date", value.isoformat()]
    if isinstance(value, Decimal):
        number = format(value, "f")
        if "." in number:
            number = number.rstrip("0").rstrip(".")
        return ["decimal", number if value else "0"]
    return value


@dataclass
class Inventory:
    """One digest per distinct business key and a digest over all observed rows."""

    rows: int
    by_key: dict[tuple, bytes]
    checksum: str


def inventory(
    rows: Iterable[Mapping[str, Any]], columns: Sequence[str], pk: Sequence[str]
) -> Inventory:
    """Fingerprint contract fields in column order, independent of scan order."""
    by_key: dict[tuple, bytes] = {}
    digests: list[bytes] = []
    for row in rows:
        key = tuple(row.get(k) for k in pk)
        if None in key:
            raise ValueError("incomplete reconciliation key")
        payload = json.dumps(
            [_canonical(row.get(c)) for c in columns], separators=(",", ":")
        )
        digest = hashlib.sha256(payload.encode("utf-8")).digest()
        by_key[key] = digest
        digests.append(digest)
    digests.sort()
    checksum = hashlib.sha256()
    for digest in digests:
        checksum.update(digest)
    return Inventory(len(digests), by_key, checksum.hexdigest())


def compare(source: Inventory, bronze: Inventory) -> dict[str, Any]:
    """Return aggregate discrepancies safe to store in the reconciliation audit."""
    source_keys = source.by_key.keys()
    bronze_keys = bronze.by_key.keys()
    missing = len(source_keys - bronze_keys)
    extra = len(bronze_keys - source_keys)
    changed = sum(
        source.by_key[k] != bronze.by_key[k] for k in source_keys & bronze_keys
    )
    duplicates = source.rows - len(source_keys) + bronze.rows - len(bronze_keys)
    return {
        "source_row_count": source.rows,
        "target_row_count": bronze.rows,
        "source_checksum": source.checksum,
        "target_checksum": bronze.checksum,
        "status": "MISMATCH" if missing or extra or changed or duplicates else "MATCH",
        "message": f"missing={missing}, extra={extra}, changed={changed}, duplicate_rows={duplicates}",
    }
