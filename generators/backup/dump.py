"""Backup source databases (MySQL + MongoDB) into generators/out/backups; no new deps."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pymysql
from pymongo import MongoClient

from generators.config import guards
from generators.config.settings import Settings

BACKUP_ROOT = Path(__file__).resolve().parents[1] / "out" / "backups"

MYSQL_TABLES = (
    "customers",
    "drivers",
    "trucks",
    "trailers",
    "routes",
    "facilities",
    "loads",
    "trips",
    "fuel_purchases",
)
MONGO_COLLECTIONS = ("delivery_events", "maintenance_records", "safety_incidents")


def _json_default(value: Any) -> Any:
    """Serialise dates/decimals."""
    import datetime as _dt
    from decimal import Decimal

    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def dump_mysql(settings: Settings, out_dir: Path) -> Path:
    """Pure-Python MySQL dump: DDL + rows as JSON; reads only."""
    guards.require_write_enabled(settings)
    guards.require_host_allowed(settings, "mysql", settings.mysql_host)
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = pymysql.connect(
        host=settings.mysql_host,
        port=settings.mysql_port,
        user=settings.mysql_user,
        password=settings.mysql_password,
        database=settings.mysql_database,
        charset="utf8mb4",
    )
    try:
        ddl: dict[str, str] = {}
        with conn.cursor() as cur:
            for table in MYSQL_TABLES:
                cur.execute(f"SHOW CREATE TABLE `{table}`")
                ddl[table] = cur.fetchone()[1]
                cur.execute(f"SELECT * FROM `{table}`")
                cols = [d[0] for d in cur.description]
                rows = [dict(zip(cols, r, strict=False)) for r in cur.fetchall()]
                (out_dir / f"mysql_{table}.json").write_text(
                    json.dumps(rows, default=_json_default), encoding="utf-8"
                )
        (out_dir / "mysql_ddl.json").write_text(
            json.dumps(ddl, indent=2), encoding="utf-8"
        )
    finally:
        conn.close()
    return out_dir


def dump_mongo(settings: Settings, out_dir: Path) -> Path:
    """Pure-Python MongoDB dump; reads only."""
    guards.require_write_enabled(settings)
    for host in guards.mongo_hosts(settings.mongo_uri):
        guards.require_host_allowed(settings, "mongo", host)
    out_dir.mkdir(parents=True, exist_ok=True)
    client = MongoClient(settings.mongo_uri)
    try:
        db = client[settings.mongo_db_name]
        for name in MONGO_COLLECTIONS:
            docs = [
                {k: v for k, v in d.items() if k != "_id"} for d in db[name].find({})
            ]
            # stringify; Mongo source stores strings anyway
            (out_dir / f"mongo_{name}.json").write_text(
                json.dumps(docs, default=_json_default), encoding="utf-8"
            )
    finally:
        client.close()
    return out_dir


def run_backup(settings: Settings, *, backup_root: Path | None = None) -> Path:
    """Dump MySQL + MongoDB into a timestamped backup dir; guarded."""
    guards.require_write_targets_allowed(settings)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_dir = (backup_root or BACKUP_ROOT) / stamp
    dump_mysql(settings, out_dir)
    dump_mongo(settings, out_dir)
    (out_dir / "BACKUP.json").write_text(
        json.dumps(
            {
                "created_at": datetime.now(UTC).isoformat(),
                "mysql_database": settings.mysql_database,
                "mongo_db_name": settings.mongo_db_name,
                "mysql_host": settings.mysql_host,
                "mongo_hosts": guards.mongo_hosts(settings.mongo_uri),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return out_dir


def main(argv: list[str] | None = None) -> int:
    """CLI: dump; prints resolved targets; guards; non-zero on failure."""
    import sys

    from generators.config.settings import SettingsError, load_settings

    try:
        settings = load_settings()
    except SettingsError as e:
        print(f"FAIL settings: {e}", file=sys.stderr)
        return 2
    print("== resolved targets (no credentials) ==")
    print(f"  mysql host={settings.mysql_host} db={settings.mysql_database}")
    print(
        f"  mongo hosts={guards.mongo_hosts(settings.mongo_uri)} db={settings.mongo_db_name}"
    )
    print(f"  GEN_ALLOW_WRITE={'1' if settings.allow_write else '0'}")
    try:
        out = run_backup(settings)
    except guards.GuardError as e:
        print(f"FAIL guard: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"FAIL backup: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print(f"backup written: {out}")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
