"""Manifest models: run metadata + every key inserted/updated/deleted per table."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from generators.core.changes import _stringify

Op = str


@dataclass
class TableKeys:
    """Per-table keys touched, by op."""

    table: str
    inserted_keys: list[dict[str, Any]] = field(default_factory=list)
    updated_keys: list[dict[str, Any]] = field(default_factory=list)
    deleted_keys: list[dict[str, Any]] = field(default_factory=list)

    def add(self, op: Op, key: dict[str, Any]) -> None:
        """Record one key under its op."""
        key = _stringify(key)
        if op == "insert":
            self.inserted_keys.append(key)
        elif op == "update":
            self.updated_keys.append(key)
        elif op == "delete":
            self.deleted_keys.append(key)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable."""
        return {
            "table": self.table,
            "inserted_keys": self.inserted_keys,
            "updated_keys": self.updated_keys,
            "deleted_keys": self.deleted_keys,
            "counts": {
                "inserted": len(self.inserted_keys),
                "updated": len(self.updated_keys),
                "deleted": len(self.deleted_keys),
            },
        }


@dataclass
class RunMetadata:
    """Run metadata; source hosts carry NO credentials."""

    run_id: str
    scenario: str
    seed: int
    scale: str
    started_at: str
    finished_at: str | None = None
    source_hosts: dict[str, Any] = field(default_factory=dict)
    watermarks_before: dict[str, str | None] = field(default_factory=dict)
    max_id_before: dict[str, str | None] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    failed: bool = False
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable."""
        return {
            "run_id": self.run_id,
            "scenario": self.scenario,
            "seed": self.seed,
            "scale": self.scale,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "source_hosts": self.source_hosts,
            "watermarks_before": self.watermarks_before,
            "max_id_before": self.max_id_before,
            "notes": self.notes,
            "failed": self.failed,
            "error": self.error,
        }


@dataclass
class Manifest:
    """Full run manifest."""

    run: RunMetadata
    tables: dict[str, TableKeys] = field(default_factory=dict)
    changes: list[dict[str, Any]] = field(default_factory=list)

    def add_change(self, change: dict[str, Any]) -> None:
        """Add one applied change; update per-table keys."""
        self.changes.append(change)
        table = change["table"]
        slot = self.tables.setdefault(table, TableKeys(table=table))
        slot.add(change["op"], change.get("key") or {})

    def totals(self) -> dict[str, int]:
        """Total inserted/updated/deleted."""
        out = {"inserted": 0, "updated": 0, "deleted": 0}
        for t in self.tables.values():
            out["inserted"] += len(t.inserted_keys)
            out["updated"] += len(t.updated_keys)
            out["deleted"] += len(t.deleted_keys)
        return out

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable manifest."""
        return {
            "run": self.run.to_dict(),
            "tables": {name: t.to_dict() for name, t in sorted(self.tables.items())},
            "changes": self.changes,
            "totals": self.totals(),
        }
