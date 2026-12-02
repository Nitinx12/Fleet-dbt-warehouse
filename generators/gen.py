"""gen.py CLI: parse flags -> settings -> guards -> (backup) -> scenario -> manifest -> summary."""

from __future__ import annotations

import argparse
import logging
import sys
import traceback
from datetime import UTC, datetime
from typing import Any

from pymongo import MongoClient
from pymysql import connections as _mysql_connections  # noqa: F401 - typing only

from generators.config import guards
from generators.config.settings import Settings, SettingsError, load_settings
from generators.connections import mongo as mongo_conn
from generators.connections import mysql as mysql_conn
from generators.connections import pg as pg_conn
from generators.core.changes import Change
from generators.manifest.models import Manifest, RunMetadata
from generators.manifest.writer import (
    MANIFEST_DIR,
    new_run_id,
    write_manifest,
    write_manifest_on_failure,
)
from generators.scenarios import bad_data, base, bulk_delete, daily, late_arriving

SCENARIOS = ("daily", "late_arriving", "bad_data", "bulk_delete")


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="generators.gen", description=__doc__)
    parser.add_argument("--scenario", choices=SCENARIOS, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--scale", default=None)
    parser.add_argument(
        "--allow-bulk-delete",
        action="store_true",
        help="explicit flag to pass GEN_MAX_DELETE_PCT for bulk_delete",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print plan + guard results; write nothing",
    )
    parser.add_argument(
        "--backup", action="store_true", help="dump source before a write run"
    )
    return parser.parse_args(argv)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def evaluate_guards(settings: Settings) -> list[dict[str, Any]]:
    """Non-raising guard results for display."""
    results: list[dict[str, Any]] = []

    def add(name: str, fn) -> None:
        try:
            fn()
            results.append({"check": name, "passed": True, "message": "ok"})
        except guards.GuardError as e:
            results.append({"check": name, "passed": False, "message": str(e)})

    add("GEN_ALLOW_WRITE=1", lambda: guards.require_write_enabled(settings))
    add(
        "mysql host allow-listed",
        lambda: guards.require_host_allowed(settings, "mysql", settings.mysql_host),
    )
    add(
        "mongo host allow-listed",
        lambda: [
            guards.require_host_allowed(settings, "mongo", h)
            for h in guards.mongo_hosts(settings.mongo_uri)
        ],
    )
    if settings.pg_host:
        add(
            "postgres host allow-listed",
            lambda: guards.require_host_allowed(
                settings, "postgres", guards.postgres_host(settings.pg_host)
            ),
        )
    return results


def _scenario_plan(
    scenario: str,
    settings: Settings,
    snapshot: base.SourceSnapshot,
    seed: int,
    scale: str,
    allow_bulk_delete: bool,
) -> base.ScenarioPlan:
    """Build a plan for a scenario from a read-only snapshot."""
    if scenario == "daily":
        return daily.build_plan(settings, snapshot, seed=seed, scale=scale)
    if scenario == "late_arriving":
        return late_arriving.build_plan(settings, snapshot, seed=seed, scale=scale)
    if scenario == "bad_data":
        return bad_data.build_plan(settings, snapshot, seed=seed, scale=scale)
    if scenario == "bulk_delete":
        return bulk_delete.build_plan(
            settings,
            snapshot,
            seed=seed,
            scale=scale,
            allow_bulk_delete=allow_bulk_delete,
        )
    raise ValueError(f"{scenario!r} must be one of {', '.join(SCENARIOS)}")


def _execute_scenario(
    scenario: str,
    settings: Settings,
    mysql,
    mongo_db,
    seed: int,
    scale: str,
    allow_bulk_delete: bool,
    applied: list[Change],
) -> base.ScenarioPlan:
    """Gather snapshot, build plan, execute; returns the plan used."""
    snapshot = base.gather_snapshot(mysql, mongo_db)
    snapshot.watermarks = _gather_watermarks(settings)
    plan = _scenario_plan(scenario, settings, snapshot, seed, scale, allow_bulk_delete)
    base.execute(plan, mysql, mongo_db, applied=applied)
    return plan


def _source_hosts(settings: Settings) -> dict[str, Any]:
    """Non-secret resolved hosts."""
    return {
        "mysql": mysql_conn.safe_host_summary(settings),
        "mongo": mongo_conn.safe_host_summary(settings),
        "postgres": pg_conn.safe_host_summary(settings),
    }


def _gather_watermarks(settings: Settings) -> dict[str, str | None]:
    """Read control.watermark read-only; empty if unavailable."""
    out: dict[str, str | None] = {}
    try:
        conn = pg_conn.connect_readonly(settings)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT s.target_table, w.watermark_value "
                    "FROM control.watermark w JOIN control.source_table s USING (source_table_id)"
                )
                for table, value in cur.fetchall():
                    out[str(table)] = None if value is None else str(value)
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - manifest note only; never fail generation on watermark read
        return out
    return out


def _read_only_mysql(settings: Settings):
    """Read-only MySQL connection for dry-run planning (never used for writes)."""
    import pymysql

    conn = pymysql.connect(
        host=settings.mysql_host,
        port=settings.mysql_port,
        user=settings.mysql_user,
        password=settings.mysql_password,
        database=settings.mysql_database,
        charset="utf8mb4",
        autocommit=True,
    )
    return conn


def main(argv: list[str] | None = None) -> int:
    """Run a scenario; non-zero exit on any failure."""
    args = _arguments(argv)
    scenario = args.scenario or "daily"
    started = _now()

    # print resolved (non-secret) targets BEFORE any write
    try:
        settings = load_settings()
    except SettingsError as e:
        print(f"FAIL settings: {e}", file=sys.stderr)
        return 2

    seed = args.seed if args.seed is not None else settings.default_seed
    try:
        scale = settings.check_scale(args.scale or settings.default_scale)
    except SettingsError as e:
        print(f"FAIL {e}", file=sys.stderr)
        return 2

    print("== resolved targets (no credentials) ==")
    for system, summary in _source_hosts(settings).items():
        print(f"  {system}: {summary}")
    print(f"  GEN_ALLOW_WRITE={'1' if settings.allow_write else '0'}")
    print(f"  GEN_ALLOWED_HOSTS={sorted(settings.allowed_hosts)}")
    print(f"  scenario={scenario} seed={seed} scale={scale} dry_run={args.dry_run}")

    guard_results = evaluate_guards(settings)

    # ---- dry run: print plan + guard results; write nothing ----
    if args.dry_run:
        print("== guard results ==")
        for r in guard_results:
            print(
                f"  [{'PASS' if r['passed'] else 'FAIL'}] {r['check']}: {r['message']}"
            )
        try:
            snapshot = _dry_run_snapshot(settings)
        except Exception as e:  # noqa: BLE001
            snapshot = base.SourceSnapshot()
            print(
                f"  note: could not read source read-only ({type(e).__name__}); planning with empty snapshot"
            )
        try:
            plan = _scenario_plan(
                scenario, settings, snapshot, seed, scale, args.allow_bulk_delete
            )
        except guards.GuardError as e:
            print(f"[FAIL] {e}")
            print("dry-run: nothing written")
            return 1
        print("== plan ==")
        print(
            f"  scenario={plan.scenario} actions={len(plan.actions)} counts={plan.counts()} per_table={plan.per_table()}"
        )
        for a in plan.actions[:50]:
            print(f"  {a.kind} {a.table} {a.key}")
        if len(plan.actions) > 50:
            print(f"  ... {len(plan.actions) - 50} more")
        for note in plan.notes:
            print(f"  note: {note}")
        print("dry-run: nothing written")
        return 0 if all(r["passed"] for r in guard_results) else 1

    # ---- real run: guards BEFORE opening any write connection ----
    try:
        guards.require_write_targets_allowed(settings)
    except guards.GuardError as e:
        print(f"FAIL guard: {e}", file=sys.stderr)
        return 1

    if args.backup:
        try:
            from generators.backup import dump

            out = dump.run_backup(settings)
            print(f"backup written: {out}")
        except Exception as e:  # noqa: BLE001
            print(f"FAIL backup: {type(e).__name__}: {e}", file=sys.stderr)
            return 1

    run_id = new_run_id(scenario, seed)
    manifest = Manifest(
        run=RunMetadata(
            run_id=run_id,
            scenario=scenario,
            seed=seed,
            scale=scale,
            started_at=started,
            source_hosts=_source_hosts(settings),
            watermarks_before=_gather_watermarks(settings),
        )
    )
    applied: list[Change] = []
    mysql = None
    mongo = None
    # capture MAX(id) before run; guards already ran; connect_write re-checks
    try:
        mysql = mysql_conn.connect_write(settings)
        mongo = mongo_conn.connect_write(settings)
        snapshot = base.gather_snapshot(mysql, mongo)
        snapshot.watermarks = _gather_watermarks(settings)
        manifest.run.max_id_before = {
            name: st.max_id for name, st in snapshot.tables.items()
        }
        plan = _scenario_plan(
            scenario, settings, snapshot, seed, scale, args.allow_bulk_delete
        )
        manifest.run.notes = list(plan.notes)
        base.execute(plan, mysql, mongo, applied=applied)
        mysql.commit()
        for change in applied:
            manifest.add_change(change.to_dict())
    except Exception as e:  # noqa: BLE001 - always write manifest on partial failure
        manifest.run.failed = True
        manifest.run.error = f"{type(e).__name__}: {e}"
        for change in applied:
            manifest.add_change(change.to_dict())
        _finish_close(mysql, mongo)
        path = write_manifest_on_failure(manifest, manifest_dir=MANIFEST_DIR)
        print(f"FAIL: {type(e).__name__}: {e}", file=sys.stderr)
        print(f"manifest (partial) written: {path}", file=sys.stderr)
        traceback.print_exc()
        return 1

    _finish_close(mysql, mongo)
    path = write_manifest(manifest, manifest_dir=MANIFEST_DIR)
    totals = manifest.totals()
    print(f"scenario={scenario} seed={seed} scale={scale}")
    print(
        f"applied: inserted={totals['inserted']} updated={totals['updated']} deleted={totals['deleted']}"
    )
    print(f"manifest: {path}")
    return 0


def _dry_run_snapshot(settings: Settings) -> base.SourceSnapshot:
    """Read-only snapshot for dry-run; guards host before connecting."""
    guards.require_host_allowed(settings, "mysql", settings.mysql_host)
    for h in guards.mongo_hosts(settings.mongo_uri):
        guards.require_host_allowed(settings, "mongo", h)
    mysql = _read_only_mysql(settings)
    mongo = MongoClient(settings.mongo_uri)
    try:
        snap = base.gather_snapshot(mysql, mongo[settings.mongo_db_name])
        snap.watermarks = _gather_watermarks(settings)
        return snap
    finally:
        mysql.close()
        mongo.close()


def _finish_close(mysql, mongo) -> None:
    """Close connections quietly."""
    try:
        if mysql is not None:
            mysql.close()
    except Exception:
        logging.getLogger("generators.gen").debug("mysql close failed", exc_info=True)
    try:
        if mongo is not None:
            mongo.client.close()
    except Exception:
        logging.getLogger("generators.gen").debug("mongo close failed", exc_info=True)


if __name__ == "__main__":
    sys.exit(main())
