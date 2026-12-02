"""Unit tests for backup restore guard + scenario plans (no DB writes)."""

from __future__ import annotations

import pytest

from generators.config.guards import GuardError
from generators.config.settings import load_settings
from generators.scenarios import bad_data, bulk_delete, late_arriving
from generators.scenarios.base import (
    PlannedAction,
    SourceSnapshot,
    TableState,
    action_sort_key,
)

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
    "GEN_ALLOWED_HOSTS": "localhost,127.0.0.1",
}


def _settings(**over: str):
    return load_settings({**BASE_ENV, **over})


def test_bulk_delete_requires_flag() -> None:
    snap = SourceSnapshot(
        tables={
            "maintenance_records": TableState(
                "maintenance_records",
                "MAINT00000002",
                None,
                10,
                tuple(f"MAINT{i:08d}" for i in range(1, 11)),
            )
        }
    )
    with pytest.raises(GuardError, match="GEN_MAX_DELETE_PCT"):
        bulk_delete.build_plan(_settings(), snap, seed=1, allow_bulk_delete=False)
    plan = bulk_delete.build_plan(_settings(), snap, seed=1, allow_bulk_delete=True)
    assert len(plan.actions) > 0 and all(a.kind == "delete" for a in plan.actions)


def test_bad_data_plan_has_invalid_records_without_db() -> None:
    snap = SourceSnapshot(
        tables={
            "customers": TableState("customers", "CUST00210", None, 210, ()),
            "loads": TableState("loads", "LOAD00085410", "2024-12-31", 85410, ()),
            "delivery_events": TableState(
                "delivery_events", "EVT00170820", None, 170820, ()
            ),
            "maintenance_records": TableState(
                "maintenance_records", "MAINT00002920", None, 2920, ()
            ),
        }
    )
    plan = bad_data.build_plan(_settings(), snap, seed=1)
    assert plan.scenario == "bad_data"
    tables = {a.table for a in plan.actions}
    assert "customers" in tables and "loads" in tables and "delivery_events" in tables
    assert plan.notes  # findings documented
    # null in non-nullable column present
    assert any(a.row and a.row.get("customer_name") is None for a in plan.actions)
    # bad enum present
    assert any(
        a.row and a.row.get("customer_type") == "NOT_A_TYPE" for a in plan.actions
    )
    # orphan reference present
    assert any(
        a.row and a.row.get("customer_id") == "ORPHAN00000" for a in plan.actions
    )


def test_late_arriving_marks_note() -> None:
    snap = SourceSnapshot(
        tables={"loads": TableState("loads", "LOAD00085410", "2024-12-31", 85410, ())}
    )
    plan = late_arriving.build_plan(
        _settings(
            GEN_LOADS_SMALL="0",
            GEN_CUSTOMERS_NEW="0",
            GEN_CUSTOMERS_UPDATED="0",
            GEN_CUSTOMERS_DELETED="0",
            GEN_MAINTENANCE_NEW="0",
            GEN_MAINTENANCE_UPDATED="0",
            GEN_MAINTENANCE_DELETED="0",
            GEN_LOAD_STATUS_CHANGE_PCT="0",
        ),
        snap,
        seed=1,
        scale="small",
    )
    assert plan.scenario == "late_arriving"
    assert any("watermark" in n for n in plan.notes)


def test_execute_sorts_inserts_in_fk_order() -> None:
    """A partial failure must never leave source orphans (parents first)."""
    rows = [
        PlannedAction(kind="insert", table="fuel_purchases", key={}, row={}),
        PlannedAction(kind="insert", table="trips", key={}, row={}),
        PlannedAction(kind="insert", table="loads", key={}, row={}),
        PlannedAction(kind="insert", table="delivery_events", key={}, row={}),
        PlannedAction(kind="insert", table="customers", key={}, row={}),
        PlannedAction(kind="update", table="loads", key={}, fields={}),
        PlannedAction(kind="delete", table="customers", key={}),
    ]
    ordered = [a.table for a in sorted(rows, key=action_sort_key)]
    assert ordered == [
        "customers",
        "loads",
        "trips",
        "fuel_purchases",
        "delivery_events",
        "loads",  # update after every insert
        "customers",  # delete last
    ]


def test_bulk_delete_refuses_referenced_tables() -> None:
    snap = SourceSnapshot(tables={"customers": TableState("customers", "CUST00210")})
    with pytest.raises(ValueError, match="orphans belong to bad_data"):
        bulk_delete.build_plan(
            _settings(), snap, seed=1, allow_bulk_delete=True, table="customers"
        )
