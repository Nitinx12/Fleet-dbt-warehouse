"""Guarded write connection to MySQL (PyMySQL); parameterized queries only."""

from __future__ import annotations

from typing import Any

import pymysql
from pymysql.connections import Connection

from generators.config import guards
from generators.config.settings import Settings

# UTC session so timestamps match the source; never string-built SQL values.
_UTC_ALIASES = {"UTC", "Z"}


def _tz_offset(server_tz: str) -> str:
    """Map a server timezone name to a MySQL numeric offset where possible."""
    if server_tz.upper() in _UTC_ALIASES:
        return "+00:00"
    return server_tz


def connect_write(settings: Settings) -> Connection:
    """Open a write connection; guards run BEFORE any connection is opened."""
    guards.require_write_enabled(settings)
    guards.require_host_allowed(settings, "mysql", settings.mysql_host)
    connect_args: dict[str, Any] = {
        "host": settings.mysql_host,
        "port": settings.mysql_port,
        "user": settings.mysql_user,
        "password": settings.mysql_password,
        "database": settings.mysql_database,
        "charset": "utf8mb4",
        "autocommit": False,
    }
    if settings.mysql_ssl_mode.upper() == "DISABLED":
        connect_args["ssl_disabled"] = True
    conn = pymysql.connect(**connect_args)
    zone = _tz_offset(settings.mysql_server_tz)
    with conn.cursor() as cur:
        cur.execute("SET time_zone = %s", (zone,))  # value bound, not formatted
    return conn


def is_local(host: str) -> bool:
    """True for obviously local/dev hosts."""
    return host.strip().lower() in {"localhost", "127.0.0.1", "::1", ""}


def safe_host_summary(settings: Settings) -> dict[str, Any]:
    """Non-secret resolved target for printing; no credentials."""
    return {
        "system": "mysql",
        "host": settings.mysql_host,
        "port": settings.mysql_port,
        "database": settings.mysql_database,
    }
