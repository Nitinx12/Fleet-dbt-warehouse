"""Read-only Postgres connection for verify; never writes."""

from __future__ import annotations

from typing import Any

import psycopg2
from psycopg2.extensions import connection as PgConnection

from generators.config import guards
from generators.config.settings import Settings

SCHEMAS = ("bronze", "silver", "gold", "audit", "control")


def connect_readonly(settings: Settings) -> PgConnection:
    """Open a read-only Postgres session; Postgres host must be allow-listed."""
    guards.require_host_allowed(
        settings, "postgres", guards.postgres_host(settings.pg_host)
    )
    query: dict[str, str] = {}
    if settings.pg_sslmode:
        query["sslmode"] = settings.pg_sslmode
    # psycopg2 has no sslmode kwarg for channel_binding separately; pass via options
    conn = psycopg2.connect(
        host=settings.pg_host,
        port=settings.pg_port,
        user=settings.pg_user,
        password=settings.pg_password,
        dbname=settings.pg_dbname,
        **({"sslmode": query["sslmode"]} if query else {}),
    )
    # belt and braces: server-enforced read-only + autocommit
    conn.set_session(readonly=True, autocommit=True)
    with conn.cursor() as cur:
        cur.execute("SET default_transaction_read_only = on")
    return conn


def safe_host_summary(settings: Settings) -> dict[str, Any]:
    """Non-secret resolved target; no credentials."""
    return {
        "system": "postgres",
        "host": settings.pg_host,
        "port": settings.pg_port,
        "database": settings.pg_dbname,
        "readonly": True,
    }
