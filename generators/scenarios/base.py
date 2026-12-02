"""Shared scaffolding for scenarios: snapshot, plan, execute; no SQL here."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal

from pymongo.database import Database
from pymysql.connections import Connection

from generators.config.settings import Settings
from generators.core.changes import Change
from generators.sources.mongo import (
    delivery_events,
    maintenance_records,
    safety_incidents,
)
from generators.sources.mysql import (
    customers,
    drivers,
    facilities,
    fuel_purchases,
    loads,
    routes,
    trailers,
    trips,
    trucks,
)

ScenarioName = Literal["daily", "late_arriving", "bad_data", "bulk_delete"]
ActionKind = Literal["insert", "update", "delete"]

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
MONGO_TABLES = ("delivery_events", "maintenance_records", "safety_incidents")


@dataclass(frozen=True)
class TableState:
    """Per-table source state captured read-only before planning."""

    table: str
    max_id: str | None = None
    max_cursor: str | None = None
    count: int = 0
    keys: tuple[str, ...] = ()


@dataclass
class SourceSnapshot:
    """Everything a scenario needs to build a plan without a database."""

    tables: dict[str, TableState] = field(default_factory=dict)
    customer_ids: list[str] = field(default_factory=list)
    unreferenced_customer_ids: list[str] = field(default_factory=list)
    route_ids: list[str] = field(default_factory=list)
    driver_ids: list[str] = field(default_factory=list)
    truck_ids: list[str] = field(default_factory=list)
    trailer_ids: list[str] = field(default_factory=list)
    facility_ids: list[str] = field(default_factory=list)
    recent_load_ids: list[str] = field(default_factory=list)
    load_ids: list[str] = field(default_factory=list)
    trip_ids: list[str] = field(default_factory=list)
    maintenance_truck_ids: list[str] = field(default_factory=list)
    watermarks: dict[str, str | None] = field(default_factory=dict)

    def state(self, table: str) -> TableState:
        """State for a table (empty default)."""
        return self.tables.get(table, TableState(table=table))

    def max_cursor(self, table: str) -> str | None:
        """Current max cursor string for an incremental table."""
        return self.state(table).max_cursor

    def watermark_for(self, table: str) -> str | None:
        """Control watermark for a source table (None when unknown)."""
        prefix = "mongo" if table in MONGO_TABLES else "mysql"
        return self.watermarks.get(f"{prefix}__{table}")


@dataclass(frozen=True)
class PlannedAction:
    """One planned change; testable without a database."""

    kind: ActionKind
    table: str
    key: dict[str, Any]
    row: dict[str, Any] | None = None
    fields: dict[str, Any] | None = None


@dataclass
class ScenarioPlan:
    """A scenario's full plan; volumes already chosen; no SQL."""

    scenario: ScenarioName
    seed: int
    scale: str
    actions: list[PlannedAction] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        """Per-op counts for a summary."""
        out: dict[str, int] = {}
        for a in self.actions:
            out[a.kind] = out.get(a.kind, 0) + 1
        return out

    def per_table(self) -> dict[str, dict[str, int]]:
        """Per-table per-op counts."""
        out: dict[str, dict[str, int]] = {}
        for a in self.actions:
            slot = out.setdefault(a.table, {})
            slot[a.kind] = slot.get(a.kind, 0) + 1
        return out


def empty_snapshot() -> SourceSnapshot:
    """A blank snapshot for testing plan construction without a database."""
    return SourceSnapshot()


# Parents before children, so a partial failure never leaves source orphans.
INSERT_ORDER = {
    "customers": 0,
    "drivers": 1,
    "trucks": 2,
    "trailers": 3,
    "routes": 4,
    "facilities": 5,
    "loads": 6,
    "trips": 7,
    "fuel_purchases": 8,
    "delivery_events": 9,
    "maintenance_records": 10,
    "safety_incidents": 11,
}
_KIND_ORDER = {"insert": 0, "update": 1, "delete": 2}


def action_sort_key(action: PlannedAction) -> tuple[int, int, str]:
    """Sort inserts in FK order; updates before deletes; tables alphabetically."""
    if action.kind == "insert":
        return (0, INSERT_ORDER.get(action.table, 99), action.table)
    return (_KIND_ORDER[action.kind], 99, action.table)


def gather_snapshot(mysql_conn: Connection, mongo_db: Database) -> SourceSnapshot:
    """Read-only capture of source state (no writes)."""
    snap = SourceSnapshot()
    # MySQL full + incremental
    mysql_max_id = {
        "customers": (customers.TABLE, customers.KEY),
        "drivers": (drivers.TABLE, drivers.KEY),
        "trucks": (trucks.TABLE, trucks.KEY),
        "trailers": (trailers.TABLE, trailers.KEY),
        "routes": (routes.TABLE, routes.KEY),
        "facilities": (facilities.TABLE, facilities.KEY),
        "loads": (loads.TABLE, loads.KEY),
        "trips": (trips.TABLE, trips.KEY),
        "fuel_purchases": (fuel_purchases.TABLE, fuel_purchases.KEY),
    }
    counts = {
        name: _mysql_count(mysql_conn, table)
        for name, (table, _k) in mysql_max_id.items()
    }
    maxids = {
        name: _mysql_max_id(mysql_conn, table, key)
        for name, (table, key) in mysql_max_id.items()
    }
    snap.customer_ids = _mysql_keys(mysql_conn, customers.TABLE, customers.KEY)
    snap.route_ids = _mysql_keys(mysql_conn, routes.TABLE, routes.KEY)
    snap.driver_ids = _mysql_keys(mysql_conn, drivers.TABLE, drivers.KEY)
    snap.truck_ids = _mysql_keys(mysql_conn, trucks.TABLE, trucks.KEY)
    snap.trailer_ids = _mysql_keys(mysql_conn, trailers.TABLE, trailers.KEY)
    snap.facility_ids = _mysql_keys(mysql_conn, facilities.TABLE, facilities.KEY)
    snap.load_ids = _mysql_keys(mysql_conn, loads.TABLE, loads.KEY)
    snap.trip_ids = _mysql_keys(mysql_conn, trips.TABLE, trips.KEY)
    snap.recent_load_ids = _mysql_recent_loads(mysql_conn)
    snap.unreferenced_customer_ids = _mysql_unreferenced_customers(mysql_conn)

    snap.tables["customers"] = TableState(
        "customers",
        maxids["customers"],
        None,
        counts["customers"],
        tuple(snap.customer_ids),
    )
    snap.tables["drivers"] = TableState(
        "drivers", maxids["drivers"], None, counts["drivers"], tuple(snap.driver_ids)
    )
    snap.tables["trucks"] = TableState(
        "trucks", maxids["trucks"], None, counts["trucks"], tuple(snap.truck_ids)
    )
    snap.tables["trailers"] = TableState(
        "trailers",
        maxids["trailers"],
        None,
        counts["trailers"],
        tuple(snap.trailer_ids),
    )
    snap.tables["routes"] = TableState(
        "routes", maxids["routes"], None, counts["routes"], tuple(snap.route_ids)
    )
    snap.tables["facilities"] = TableState(
        "facilities",
        maxids["facilities"],
        None,
        counts["facilities"],
        tuple(snap.facility_ids),
    )
    snap.tables["loads"] = TableState(
        "loads",
        maxids["loads"],
        _to_str(_mysql_max_cursor(mysql_conn, loads.TABLE, loads.CURSOR)),
        counts["loads"],
        tuple(snap.load_ids),
    )
    snap.tables["trips"] = TableState(
        "trips",
        maxids["trips"],
        _to_str(_mysql_max_cursor(mysql_conn, trips.TABLE, trips.CURSOR)),
        counts["trips"],
        tuple(snap.trip_ids),
    )
    snap.tables["fuel_purchases"] = TableState(
        "fuel_purchases",
        maxids["fuel_purchases"],
        _to_str(
            _mysql_max_cursor(mysql_conn, fuel_purchases.TABLE, fuel_purchases.CURSOR)
        ),
        counts["fuel_purchases"],
        (),
    )

    # Mongo
    snap.tables["maintenance_records"] = TableState(
        "maintenance_records",
        maintenance_records.max_id(mongo_db),
        None,
        maintenance_records.count(mongo_db),
        tuple(maintenance_records.all_keys(mongo_db)),
    )
    snap.tables["safety_incidents"] = TableState(
        "safety_incidents",
        safety_incidents.max_id(mongo_db),
        None,
        safety_incidents.count(mongo_db),
        tuple(safety_incidents.all_keys(mongo_db)),
    )
    snap.tables["delivery_events"] = TableState(
        "delivery_events",
        delivery_events.max_id(mongo_db),
        delivery_events.max_cursor(mongo_db),
        delivery_events.count(mongo_db),
        (),
    )
    snap.maintenance_truck_ids = list(snap.truck_ids)
    return snap


def _to_str(value: Any) -> str | None:
    """Stringify a cursor for snapshot."""
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _mysql_count(conn: Connection, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM `{table}`")
        return int(cur.fetchone()[0])


def _mysql_max_id(conn: Connection, table: str, key: str) -> str | None:
    with conn.cursor() as cur:
        cur.execute(f"SELECT `{key}` FROM `{table}` ORDER BY `{key}` DESC LIMIT 1")
        row = cur.fetchone()
    return None if not row or row[0] is None else str(row[0])


def _mysql_max_cursor(conn: Connection, table: str, cursor: str) -> Any:
    with conn.cursor() as cur:
        cur.execute(f"SELECT MAX(`{cursor}`) FROM `{table}`")
        row = cur.fetchone()
    return row[0] if row else None


def _mysql_keys(conn: Connection, table: str, key: str) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(f"SELECT `{key}` FROM `{table}` ORDER BY `{key}`")
        return [str(r[0]) for r in cur.fetchall() if r[0] is not None]


def _mysql_recent_loads(conn: Connection, limit: int = 500) -> list[str]:
    """Most recent loads (by load_date then id) for status changes."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT load_id FROM loads ORDER BY load_date DESC, load_id DESC LIMIT %s",
            (limit,),
        )
        return [str(r[0]) for r in cur.fetchall() if r[0]]


def _mysql_unreferenced_customers(conn: Connection) -> list[str]:
    """Customers with no loads referencing them (safe to delete)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT c.customer_id FROM customers c "
            "LEFT JOIN loads l ON l.customer_id = c.customer_id "
            "WHERE l.customer_id IS NULL ORDER BY c.customer_id"
        )
        return [str(r[0]) for r in cur.fetchall() if r[0]]


def execute(
    plan: ScenarioPlan,
    mysql_conn: Connection,
    mongo_db: Database,
    *,
    applied: list[Change] | None = None,
) -> list[Change]:
    """Apply a plan through sources/; commit per action; record applied changes.

    On failure, roll back the failing action, keep prior committed actions,
    append applied-so-far to `applied`, and re-raise.
    """
    out = applied if applied is not None else []
    for action in sorted(plan.actions, key=action_sort_key):
        try:
            change = _apply(action, mysql_conn, mongo_db)
        except Exception:
            mysql_conn.rollback()
            raise
        mysql_conn.commit()
        out.append(change)
    return out


def _apply(action: PlannedAction, mysql_conn: Connection, mongo_db: Database) -> Change:
    """Dispatch one action to its one-table source module."""
    t = action.table
    if t in MONGO_TABLES:
        return _apply_mongo(action, mongo_db)
    return _apply_mysql(action, mysql_conn)


def _apply_mysql(action: PlannedAction, conn: Connection) -> Change:
    t = action.table
    key_val = next(iter(action.key.values()))
    if action.kind == "insert":
        fn = _MYSQL_INSERT[t]
        return fn(conn, action.row or {})
    if action.kind == "update":
        fn = _MYSQL_UPDATE[t]
        return fn(conn, key_val, action.fields or {})
    fn = _MYSQL_DELETE[t]
    return fn(conn, key_val)


def _apply_mongo(action: PlannedAction, db: Database) -> Change:
    t = action.table
    key_val = next(iter(action.key.values()))
    if action.kind == "insert":
        return _MONGO_INSERT[t](db, action.row or {})
    if action.kind == "update":
        return _MONGO_UPDATE[t](db, key_val, action.fields or {})
    return _MONGO_DELETE[t](db, key_val)


_MYSQL_INSERT = {
    "customers": customers.insert,
    "drivers": drivers.insert,
    "trucks": trucks.insert,
    "trailers": trailers.insert,
    "routes": routes.insert,
    "facilities": facilities.insert,
    "loads": loads.insert,
    "trips": trips.insert,
    "fuel_purchases": fuel_purchases.insert,
}
_MYSQL_UPDATE = {
    "customers": customers.update,
    "drivers": drivers.update,
    "trucks": trucks.update,
    "trailers": trailers.update,
    "routes": routes.update,
    "facilities": facilities.update,
    "loads": loads.update,
    "trips": trips.update,
    "fuel_purchases": fuel_purchases.update,
}
_MYSQL_DELETE = {
    "customers": customers.delete,
    "drivers": drivers.delete,
    "trucks": trucks.delete,
    "trailers": trailers.delete,
    "routes": routes.delete,
    "facilities": facilities.delete,
    "loads": loads.delete,
    "trips": trips.delete,
    "fuel_purchases": fuel_purchases.delete,
}
_MONGO_INSERT = {
    "delivery_events": delivery_events.insert,
    "maintenance_records": maintenance_records.insert,
    "safety_incidents": safety_incidents.insert,
}
_MONGO_UPDATE = {
    "delivery_events": delivery_events.update,
    "maintenance_records": maintenance_records.update,
    "safety_incidents": safety_incidents.update,
}
_MONGO_DELETE = {
    "delivery_events": delivery_events.delete,
    "maintenance_records": maintenance_records.delete,
    "safety_incidents": safety_incidents.delete,
}


def settings_summary(settings: Settings) -> dict[str, Any]:
    """Non-secret settings echo for plan metadata."""
    return {
        "max_delete_pct": settings.max_delete_pct,
        "default_scale": settings.default_scale,
    }
