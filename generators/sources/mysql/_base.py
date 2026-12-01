"""Shared parameterized SQL for one-table MySQL source modules."""

from __future__ import annotations

import re
from typing import Any

from pymysql.connections import Connection

from generators.core.changes import Change, delete, insert, update

_SAFE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _ident(name: str) -> str:
    """Reject unsafe identifiers; table/column names are code, never values."""
    if not _SAFE_IDENT.match(name):
        raise ValueError(f"unsafe identifier {name!r}")
    return name


def _where_key(table_key: str, key: dict[str, Any]) -> tuple[str, list[Any]]:
    """Build a parameterized WHERE clause for a key dict."""
    cols = sorted(key)
    clause = " AND ".join(f"`{_ident(c)}` = %s" for c in cols)
    return clause, [key[c] for c in cols]


def fetch_one(
    conn: Connection, table: str, key: dict[str, Any]
) -> dict[str, Any] | None:
    """Read one row by key."""
    where, params = _where_key(_ident(table), key)
    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM `{_ident(table)}` WHERE {where}", params)
        row = cur.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row, strict=False))


def insert_row(
    conn: Connection,
    table: str,
    columns: list[str],
    row: dict[str, Any],
    key_cols: list[str],
) -> Change:
    """INSERT one row; return an insert change record."""
    cols = [_ident(c) for c in columns]
    placeholders = ", ".join(["%s"] * len(cols))
    col_list = ", ".join(f"`{c}`" for c in cols)
    sql = f"INSERT INTO `{_ident(table)}` ({col_list}) VALUES ({placeholders})"
    with conn.cursor() as cur:
        cur.execute(sql, [row[c] for c in columns])
    key = {k: row[k] for k in key_cols}
    return insert(table, key, dict(row))


def update_row(
    conn: Connection,
    table: str,
    key: dict[str, Any],
    fields: dict[str, Any],
    *,
    key_cols: list[str],
) -> Change:
    """UPDATE non-key columns by key; return update change with before/after."""
    before = fetch_one(conn, table, key)
    if before is None:
        raise ValueError(f"{table} row not found for key {sorted(key)}")
    assignable = {k: v for k, v in fields.items() if k not in key_cols}
    set_cols = [_ident(c) for c in assignable]
    if not set_cols:
        after = before
    else:
        assignments = ", ".join(f"`{_ident(c)}` = %s" for c in set_cols)
        where, wparams = _where_key(table, key)
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE `{_ident(table)}` SET {assignments} WHERE {where}",
                [assignable[c] for c in set_cols] + wparams,
            )
        after = fetch_one(conn, table, key) or before
    return update(table, {k: before.get(k) for k in key}, before, after)


def delete_row(conn: Connection, table: str, key: dict[str, Any]) -> Change:
    """DELETE one row by key; return delete change with before snapshot."""
    before = fetch_one(conn, table, key)
    if before is None:
        raise ValueError(f"{table} row not found for key {sorted(key)}")
    where, params = _where_key(table, key)
    with conn.cursor() as cur:
        cur.execute(f"DELETE FROM `{_ident(table)}` WHERE {where}", params)
    return delete(table, {k: before.get(k) for k in key}, before)


def max_id(conn: Connection, table: str, key: str) -> str | None:
    """Current MAX(key) (numeric-suffix ordering handled by caller)."""
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT `{_ident(key)}` FROM `{_ident(table)}` ORDER BY `{_ident(key)}` DESC LIMIT 1"
        )
        row = cur.fetchone()
    return None if row is None or row[0] is None else str(row[0])


def max_cursor(conn: Connection, table: str, cursor: str) -> Any:
    """Current MAX(cursor)."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT MAX(`{_ident(cursor)}`) FROM `{_ident(table)}`")
        row = cur.fetchone()
    return row[0] if row else None


def count(conn: Connection, table: str) -> int:
    """Row count."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM `{_ident(table)}`")
        return int(cur.fetchone()[0])


def all_keys(conn: Connection, table: str, key: str) -> list[str]:
    """All key values, sorted, for deterministic selection."""
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT `{_ident(key)}` FROM `{_ident(table)}` ORDER BY `{_ident(key)}`"
        )
        return [str(r[0]) for r in cur.fetchall() if r[0] is not None]
