"""Restore source databases from a dump; restore is a WRITE; guarded like writes."""

from __future__ import annotations

import json
from pathlib import Path

import pymysql
from pymongo import MongoClient

from generators.backup.dump import MONGO_COLLECTIONS, MYSQL_TABLES
from generators.config import guards
from generators.config.settings import Settings


def restore_mysql(settings: Settings, backup_dir: Path) -> None:
    """Clear + reinsert MySQL tables from dump; guarded before any write."""
    guards.require_write_enabled(settings)
    guards.require_host_allowed(settings, "mysql", settings.mysql_host)
    conn = pymysql.connect(
        host=settings.mysql_host,
        port=settings.mysql_port,
        user=settings.mysql_user,
        password=settings.mysql_password,
        database=settings.mysql_database,
        charset="utf8mb4",
        autocommit=False,
    )
    try:
        with conn.cursor() as cur:
            for table in MYSQL_TABLES:
                rows = json.loads(
                    (backup_dir / f"mysql_{table}.json").read_text(encoding="utf-8")
                )
                cur.execute(f"DELETE FROM `{table}`")
                if rows:
                    cols = list(rows[0].keys())
                    col_list = ", ".join(f"`{c}`" for c in cols)
                    placeholders = ", ".join(["%s"] * len(cols))
                    sql = f"INSERT INTO `{table}` ({col_list}) VALUES ({placeholders})"
                    cur.executemany(sql, [[r.get(c) for c in cols] for r in rows])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def restore_mongo(settings: Settings, backup_dir: Path) -> None:
    """Drop + reinsert Mongo collections from dump; guarded before any write."""
    guards.require_write_enabled(settings)
    for host in guards.mongo_hosts(settings.mongo_uri):
        guards.require_host_allowed(settings, "mongo", host)
    client = MongoClient(settings.mongo_uri)
    try:
        db = client[settings.mongo_db_name]
        for name in MONGO_COLLECTIONS:
            docs = json.loads(
                (backup_dir / f"mongo_{name}.json").read_text(encoding="utf-8")
            )
            db[name].delete_many({})
            if docs:
                db[name].insert_many(docs)
    finally:
        client.close()


def restore(settings: Settings, backup_dir: Path) -> None:
    """Restore MySQL + MongoDB from a dump dir; guarded the same as writes."""
    guards.require_write_targets_allowed(settings)
    backup_dir = Path(backup_dir)
    if not backup_dir.is_dir():
        raise FileNotFoundError(f"backup dir not found: {backup_dir}")
    restore_mysql(settings, backup_dir)
    restore_mongo(settings, backup_dir)


def main(argv: list[str] | None = None) -> int:
    """CLI: restore <backup_dir>; prints resolved targets; guards; non-zero on failure."""
    import sys

    from generators.config.settings import SettingsError, load_settings

    args = list(argv if argv is not None else sys.argv[1:])
    if not args:
        print(
            "usage: python -m generators.backup.restore <backup_dir>", file=sys.stderr
        )
        return 2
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
        restore(settings, Path(args[0]))
    except guards.GuardError as e:
        print(f"FAIL guard: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"FAIL restore: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print("restore complete")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
