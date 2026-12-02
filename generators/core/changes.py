"""One change record applied to a source table."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Op = Literal["insert", "update", "delete"]

Row = dict[str, Any]


@dataclass(frozen=True)
class Change:
    """A single applied change: op, table, key, before, after."""

    op: Op
    table: str
    key: dict[str, Any]
    before: Row | None = None
    after: Row | None = None

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form (values stringified)."""
        return {
            "op": self.op,
            "table": self.table,
            "key": _stringify(self.key),
            "before": _stringify(self.before),
            "after": _stringify(self.after),
        }


def _stringify(value: Any) -> Any:
    """Recursively stringify for JSON; Decimal/date/datetime -> str."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, dict):
        return {k: _stringify(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_stringify(v) for v in value]
    return str(value)


def insert(table: str, key: dict[str, Any], after: Row) -> Change:
    """An inserted row."""
    return Change(op="insert", table=table, key=key, before=None, after=after)


def update(table: str, key: dict[str, Any], before: Row, after: Row) -> Change:
    """An updated row (before + after snapshots)."""
    return Change(op="update", table=table, key=key, before=before, after=after)


def delete(table: str, key: dict[str, Any], before: Row | None) -> Change:
    """A deleted row (before snapshot)."""
    return Change(op="delete", table=table, key=key, before=before, after=None)


@dataclass
class ChangeLog:
    """Accumulates applied changes per table."""

    changes: list[Change] = field(default_factory=list)

    def add(self, change: Change) -> None:
        """Append one applied change."""
        self.changes.append(change)

    def extend(self, changes: list[Change]) -> None:
        """Append many applied changes."""
        self.changes.extend(changes)
