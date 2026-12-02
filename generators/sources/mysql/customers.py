"""customers source: one table only; no scenario knowledge."""

from __future__ import annotations

from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change
from generators.sources.mysql import _base

TABLE = "customers"
KEY = "customer_id"
KEY_COLS = [KEY]
COLUMNS = [
    "customer_id",
    "customer_name",
    "customer_type",
    "credit_terms_days",
    "primary_freight_type",
    "account_status",
    "contract_start_date",
    "annual_revenue_potential",
    "loaded_at",
]
CUSTOMER_TYPES = ("Contract", "Spot", "Dedicated")
ACCOUNT_STATUSES = ("Active", "Inactive")
FREIGHT_TYPES = (
    "Automotive",
    "Consumer Goods",
    "Electronics",
    "Food/Beverage",
    "General",
    "Retail",
)
CREDIT_TERMS = (15, 30, 45, 60)
ID_PREFIX = "CUST"
ID_WIDTH = 5
LOADED_AT = "1970-01-01T00:00:00Z"


def max_id(conn: Connection) -> str | None:
    """Current MAX(customer_id)."""
    return _base.max_id(conn, TABLE, KEY)


def count(conn: Connection) -> int:
    """Row count."""
    return _base.count(conn, TABLE)


def all_keys(conn: Connection) -> list[str]:
    """All customer ids sorted."""
    return _base.all_keys(conn, TABLE, KEY)


def insert(conn: Connection, row: dict[str, Any]) -> Change:
    """Insert one contract-valid customer."""
    return _base.insert_row(conn, TABLE, COLUMNS, row, KEY_COLS)


def update(conn: Connection, key: str, fields: dict[str, Any]) -> Change:
    """Update non-key columns of one customer."""
    return _base.update_row(conn, TABLE, {KEY: key}, fields, key_cols=KEY_COLS)


def delete(conn: Connection, key: str) -> Change:
    """Delete one customer."""
    return _base.delete_row(conn, TABLE, {KEY: key})
