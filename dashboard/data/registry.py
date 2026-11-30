"""Load the views.yml allowlist; nothing outside it may be queried."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

_CONTRACT = Path(__file__).resolve().parents[1] / "contracts" / "views.yml"
_VIEW_NAME = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")

KNOWN_TYPES = frozenset({"text", "int", "bigint", "timestamp", "numeric", "bool"})


class UnknownViewError(ValueError):
    """Raised when a view is not on the allowlist."""


class ContractError(ValueError):
    """Raised when views.yml is missing or malformed."""


@dataclass(frozen=True)
class ViewSpec:
    """Contract for one allowlisted view."""

    name: str
    ttl_seconds: int
    description: str
    columns: dict[str, str]
    time_column: str | None = None
    status_column: str | None = None


def _parse(name: str, raw: object) -> ViewSpec:
    if not isinstance(name, str) or not _VIEW_NAME.fullmatch(name):
        raise ContractError(f"{name!r}: invalid view name")
    if not isinstance(raw, dict):
        raise ContractError(f"{name}: expected a mapping")
    ttl = raw.get("ttl_seconds")
    columns = raw.get("columns")
    if not isinstance(ttl, int) or ttl <= 0:
        raise ContractError(f"{name}: ttl_seconds must be a positive integer")
    if not isinstance(columns, dict) or not columns:
        raise ContractError(f"{name}: columns must be a non-empty mapping")
    for column, column_type in columns.items():
        if column_type not in KNOWN_TYPES:
            raise ContractError(f"{name}.{column}: unknown type {column_type!r}")
    description = raw.get("description", "")
    if not isinstance(description, str):
        raise ContractError(f"{name}: description must be a string")
    time_column = raw.get("time_column")
    status_column = raw.get("status_column")
    for field, value in (
        ("time_column", time_column),
        ("status_column", status_column),
    ):
        if value is not None and (not isinstance(value, str) or value not in columns):
            raise ContractError(f"{name}: {field} must name a contracted column")
    return ViewSpec(
        name=name,
        ttl_seconds=ttl,
        description=description,
        columns=columns,
        time_column=time_column,
        status_column=status_column,
    )


@lru_cache(maxsize=1)
def load_views() -> dict[str, ViewSpec]:
    """Return every allowlisted view, keyed by ``schema.view``."""
    try:
        document = yaml.safe_load(_CONTRACT.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ContractError(f"cannot read {_CONTRACT.name}") from exc
    views = document.get("views")
    if not isinstance(views, dict) or not views:
        raise ContractError("views.yml has no views")
    return {name: _parse(name, raw) for name, raw in views.items()}


def spec_for(view: str) -> ViewSpec:
    """Return the contract for ``view`` or raise ``UnknownViewError``."""
    spec = load_views().get(view)
    if spec is None:
        raise UnknownViewError(view)
    return spec
