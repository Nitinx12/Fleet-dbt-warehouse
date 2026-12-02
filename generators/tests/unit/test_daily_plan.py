"""Unit tests for daily scenario plan construction (no database)."""

from __future__ import annotations

from generators.config.settings import load_settings
from generators.scenarios import daily
from generators.scenarios.base import SourceSnapshot, TableState

BASE_ENV = {
    "MYSQL_HOST": "localhost",
    "MYSQL_PORT": "3306",
    "MYSQL_USER": "u",
    "MYSQL_PASSWORD": "p",
    "MYSQL_DATABASE": "fleet_registry",
    "MONGO_URI": "mongodb://localhost:27017/fleet_operations",
    "MONGO_DB_NAME": "fleet_operations",
    "PG_HOST": "localhost",
    "PG_PORT": "5432",
    "PG_USER": "u",
    "PG_PASSWORD": "p",
    "PG_DBNAME": "fleet_warehouse",
}


def _settings(**over: str):
    return load_settings({**BASE_ENV, **over})


def _snapshot() -> SourceSnapshot:
    snap = SourceSnapshot()
    snap.tables = {
        "customers": TableState(
            "customers", "CUST00210", None, 210, ("CUST00001", "CUST00210")
        ),
        "routes": TableState("routes", "RTE00058", None, 58, ("RTE00001", "RTE00058")),
        "drivers": TableState(
            "drivers", "DRV00150", None, 150, ("DRV00001", "DRV00150")
        ),
        "trucks": TableState("trucks", "TRK00120", None, 120, ("TRK00001", "TRK00120")),
        "trailers": TableState(
            "trailers", "TRL00180", None, 180, ("TRL00001", "TRL00180")
        ),
        "facilities": TableState(
            "facilities", "FAC00050", None, 50, ("FAC00001", "FAC00050")
        ),
        "loads": TableState(
            "loads", "LOAD00085410", "2024-12-31", 85410, ("LOAD00000001",)
        ),
        "trips": TableState(
            "trips", "TRIP00085410", "2024-12-31", 85410, ("TRIP00000001",)
        ),
        "fuel_purchases": TableState(
            "fuel_purchases", "FUEL00196442", "2025-01-02 23:00:00", 196442, ()
        ),
        "delivery_events": TableState(
            "delivery_events", "EVT00170820", "2025-01-02 19:21:42.629833", 170820, ()
        ),
        "maintenance_records": TableState(
            "maintenance_records",
            "MAINT00002920",
            None,
            2920,
            ("MAINT00000001", "MAINT00002920"),
        ),
        "safety_incidents": TableState(
            "safety_incidents", "INC00000170", None, 170, ("INC00000001",)
        ),
    }
    snap.customer_ids = ["CUST00001", "CUST00210"]
    snap.unreferenced_customer_ids = ["CUST00210"]
    snap.route_ids = ["RTE00001", "RTE00058"]
    snap.driver_ids = ["DRV00001", "DRV00150"]
    snap.truck_ids = ["TRK00001", "TRK00120"]
    snap.trailer_ids = ["TRL00001"]
    snap.facility_ids = ["FAC00001"]
    snap.recent_load_ids = ["LOAD00085410", "LOAD00085409"]
    snap.maintenance_truck_ids = ["TRK00001"]
    return snap


def test_daily_plan_is_deterministic_without_database() -> None:
    s = _settings(GEN_LOADS_SMALL="3")
    snap = _snapshot()
    a = daily.build_plan(s, snap, seed=42, scale="small")
    b = daily.build_plan(s, snap, seed=42, scale="small")
    assert [x.kind for x in a.actions] == [x.kind for x in b.actions]
    assert [x.table for x in a.actions] == [x.table for x in b.actions]
    assert a.counts() == b.counts()


def test_daily_small_scale_loads_count() -> None:
    s = _settings(
        GEN_LOADS_SMALL="3",
        GEN_CUSTOMERS_NEW="0",
        GEN_CUSTOMERS_UPDATED="0",
        GEN_CUSTOMERS_DELETED="0",
        GEN_MAINTENANCE_NEW="0",
        GEN_MAINTENANCE_UPDATED="0",
        GEN_MAINTENANCE_DELETED="0",
        GEN_LOAD_STATUS_CHANGE_PCT="0",
    )
    plan = daily.build_plan(s, _snapshot(), seed=1, scale="small")
    per = plan.per_table()
    assert per.get("loads", {}).get("insert", 0) == 3
    assert per.get("trips", {}).get("insert", 0) == 3
    assert per.get("delivery_events", {}).get("insert", 0) == 3 * daily.EVENTS_PER_LOAD
    assert per.get("fuel_purchases", {}).get("insert", 0) == 3 * daily.FUEL_PER_LOAD


def test_daily_customers_and_maintenance_counts() -> None:
    s = _settings(
        GEN_LOADS_SMALL="0",
        GEN_CUSTOMERS_NEW="2",
        GEN_CUSTOMERS_UPDATED="1",
        GEN_CUSTOMERS_DELETED="1",
        GEN_MAINTENANCE_NEW="4",
        GEN_MAINTENANCE_UPDATED="1",
        GEN_MAINTENANCE_DELETED="1",
        GEN_LOAD_STATUS_CHANGE_PCT="0",
    )
    plan = daily.build_plan(s, _snapshot(), seed=7, scale="small")
    per = plan.per_table()
    assert per["customers"]["insert"] == 2
    assert per["customers"].get("delete", 0) == 1
    assert per["maintenance_records"]["insert"] == 4


def test_daily_incremental_cursor_after_watermark() -> None:
    s = _settings(
        GEN_LOADS_SMALL="1",
        GEN_CUSTOMERS_NEW="0",
        GEN_CUSTOMERS_UPDATED="0",
        GEN_CUSTOMERS_DELETED="0",
        GEN_MAINTENANCE_NEW="0",
        GEN_MAINTENANCE_UPDATED="0",
        GEN_MAINTENANCE_DELETED="0",
        GEN_LOAD_STATUS_CHANGE_PCT="0",
    )
    plan = daily.build_plan(s, _snapshot(), seed=1, scale="small")
    load = next(a for a in plan.actions if a.table == "loads" and a.kind == "insert")
    assert load.row["load_date"] == "2025-01-01"  # MAX(load_date)+1 day
    trip = next(a for a in plan.actions if a.table == "trips" and a.kind == "insert")
    assert trip.row["dispatch_date"] == "2025-01-01"
    ev = next(
        a for a in plan.actions if a.table == "delivery_events" and a.kind == "insert"
    )
    assert ev.row["scheduled_datetime"].startswith("2025-01-03")


def test_daily_cursor_floored_at_watermark_when_source_restored() -> None:
    """Restored source: MAX(cursor) sits ON the watermark; new rows must pass it."""
    s = _settings(
        GEN_LOADS_SMALL="1",
        GEN_CUSTOMERS_NEW="0",
        GEN_CUSTOMERS_UPDATED="0",
        GEN_CUSTOMERS_DELETED="0",
        GEN_MAINTENANCE_NEW="0",
        GEN_MAINTENANCE_UPDATED="0",
        GEN_MAINTENANCE_DELETED="0",
        GEN_LOAD_STATUS_CHANGE_PCT="0",
    )
    snap = _snapshot()
    snap.watermarks = {
        "mysql__loads": "2025-01-03",
        "mysql__trips": "2025-01-03",
        "mysql__fuel_purchases": "2025-01-06 10:30:00",
        "mongo__delivery_events": "2025-01-05 23:48:42.629833",
    }
    plan = daily.build_plan(s, snap, seed=1, scale="small")
    load = next(a for a in plan.actions if a.table == "loads" and a.kind == "insert")
    assert load.row["load_date"] == "2025-01-04"  # watermark + 1 day, not MAX + 1
    trip = next(a for a in plan.actions if a.table == "trips" and a.kind == "insert")
    assert trip.row["dispatch_date"] == "2025-01-04"
    fuel = next(
        a for a in plan.actions if a.table == "fuel_purchases" and a.kind == "insert"
    )
    assert fuel.row["purchase_date"] > "2025-01-06 10:30:00"
    ev = next(
        a for a in plan.actions if a.table == "delivery_events" and a.kind == "insert"
    )
    assert ev.row["scheduled_datetime"] > "2025-01-05 23:48:42.629833"


def test_daily_ids_continue_from_max_keeping_format() -> None:
    s = _settings(
        GEN_LOADS_SMALL="1",
        GEN_CUSTOMERS_NEW="1",
        GEN_CUSTOMERS_UPDATED="0",
        GEN_CUSTOMERS_DELETED="0",
        GEN_MAINTENANCE_NEW="1",
        GEN_MAINTENANCE_UPDATED="0",
        GEN_MAINTENANCE_DELETED="0",
        GEN_LOAD_STATUS_CHANGE_PCT="0",
    )
    plan = daily.build_plan(s, _snapshot(), seed=1, scale="small")
    cust = next(
        a for a in plan.actions if a.table == "customers" and a.kind == "insert"
    )
    assert cust.key["customer_id"] == "CUST00211"
    load = next(a for a in plan.actions if a.table == "loads" and a.kind == "insert")
    assert load.key["load_id"] == "LOAD00085411"
    maint = next(
        a
        for a in plan.actions
        if a.table == "maintenance_records" and a.kind == "insert"
    )
    assert maint.key["maintenance_id"] == "MAINT00002921"


def test_daily_delete_only_unreferenced_customers_and_under_limit() -> None:
    s = _settings(GEN_LOADS_SMALL="0", GEN_CUSTOMERS_DELETED="5")
    plan = daily.build_plan(s, _snapshot(), seed=1, scale="small")
    deleted = [a for a in plan.actions if a.table == "customers" and a.kind == "delete"]
    assert len(deleted) == 1  # only CUST00210 is unreferenced


def test_daily_load_status_change_does_not_move_cursor() -> None:
    s = _settings(
        GEN_LOADS_SMALL="0",
        GEN_LOAD_STATUS_CHANGE_PCT="100",
        GEN_CUSTOMERS_NEW="0",
        GEN_CUSTOMERS_UPDATED="0",
        GEN_CUSTOMERS_DELETED="0",
        GEN_MAINTENANCE_NEW="0",
        GEN_MAINTENANCE_UPDATED="0",
        GEN_MAINTENANCE_DELETED="0",
    )
    plan = daily.build_plan(s, _snapshot(), seed=3, scale="small")
    updates = [a for a in plan.actions if a.table == "loads" and a.kind == "update"]
    assert updates
    for a in updates:
        assert set(a.fields or {}) == {"load_status"}  # cursor not moved
