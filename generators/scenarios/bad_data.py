"""bad_data scenario: nulls, bad enums, orphan keys, duplicate keys (pipeline findings)."""

from __future__ import annotations

from pymongo.database import Database
from pymysql.connections import Connection

from generators.config.settings import Settings
from generators.core.changes import Change
from generators.core.ids import format_id, parse_id
from generators.scenarios.base import (
    PlannedAction,
    ScenarioPlan,
    SourceSnapshot,
    execute,
)

SCENARIO = "bad_data"
LOADED_AT = "1970-01-01T00:00:00Z"
ORPHAN = "ORPHAN00000"


def _next(existing: str | None, prefix: str, width: int) -> str:
    """Next id or a fresh synthetic one."""
    if existing:
        pfx, num, w = parse_id(existing)
        return format_id(pfx or prefix, num + 1, w)
    return format_id(prefix, 1, width)


def build_plan(
    settings: Settings,
    snapshot: SourceSnapshot,
    *,
    seed: int | None = None,
    scale: str | None = None,
) -> ScenarioPlan:
    """Produce contract-invalid records; pipeline must report findings, generator not 'fix'."""
    seed = settings.default_seed if seed is None else seed
    scale = settings.check_scale(scale or settings.default_scale)
    plan = ScenarioPlan(scenario=SCENARIO, seed=seed, scale=scale)
    cust_max = snapshot.state("customers").max_id
    maint_max = snapshot.state("maintenance_records").max_id

    # 1) null in a contract-non-nullable column (source MySQL may allow; pipeline finding)
    cid = _next(cust_max, "CUST", 5)
    plan.actions.append(
        PlannedAction(
            kind="insert",
            table="customers",
            key={"customer_id": cid},
            row={
                "customer_id": cid,
                "customer_name": None,
                "customer_type": "Spot",
                "credit_terms_days": 30,
                "primary_freight_type": "General",
                "account_status": "Active",
                "contract_start_date": "2024-01-01",
                "annual_revenue_potential": 1000,
                "loaded_at": LOADED_AT,
            },
        )
    )
    plan.notes.append(
        "null customer_name violates contract non-nullable; pipeline finding"
    )

    # 2) bad enum value
    cid2 = _next(cid, "CUST", 5)
    plan.actions.append(
        PlannedAction(
            kind="insert",
            table="customers",
            key={"customer_id": cid2},
            row={
                "customer_id": cid2,
                "customer_name": "Sample Bad Enum",
                "customer_type": "NOT_A_TYPE",
                "credit_terms_days": 30,
                "primary_freight_type": "General",
                "account_status": "Active",
                "contract_start_date": "2024-01-01",
                "annual_revenue_potential": 1000,
                "loaded_at": LOADED_AT,
            },
        )
    )
    plan.notes.append(
        "customer_type 'NOT_A_TYPE' not in accepted_values; silver maps to Unknown / test finding"
    )

    # 3) orphan key reference (load -> nonexistent customer/route)
    load_max = snapshot.state("loads").max_id
    lid = _next(load_max, "LOAD", 8)
    plan.actions.append(
        PlannedAction(
            kind="insert",
            table="loads",
            key={"load_id": lid},
            row={
                "load_id": lid,
                "customer_id": ORPHAN,
                "route_id": ORPHAN,
                "load_date": "2025-01-01",
                "load_type": "Dry Van",
                "weight_lbs": 1000,
                "pieces": 1,
                "revenue": "100.00",
                "fuel_surcharge": "0.0000",
                "accessorial_charges": 0,
                "load_status": "Booked",
                "booking_type": "Spot",
                "loaded_at": LOADED_AT,
            },
        )
    )
    plan.notes.append("orphan customer_id/route_id reference; pipeline finding")

    # 4) duplicate key: Mongo has no source PK; a duplicate event_id is a pipeline finding
    ekeys = (
        sorted(snapshot.state("delivery_events").keys)
        if snapshot.state("delivery_events").keys
        else []
    )
    dup_id = (
        ekeys[0]
        if ekeys
        else (snapshot.state("delivery_events").max_id or "EVT00000001")
    )
    plan.actions.append(
        PlannedAction(
            kind="insert",
            table="delivery_events",
            key={"event_id": dup_id},
            row={
                "event_id": dup_id,
                "load_id": lid,
                "trip_id": ORPHAN,
                "event_type": "Pickup",
                "facility_id": ORPHAN,
                "scheduled_datetime": "2025-01-01 00:00:00.000000",
                "actual_datetime": "2025-01-01 00:00:00.000000",
                "detention_minutes": "0",
                "on_time_flag": "True",
                "location_city": "Sample",
                "location_state": "TX",
                "loaded_at": LOADED_AT,
            },
        )
    )
    plan.notes.append(
        "duplicate event_id in Mongo source; silver dedupes by _ingested_at; pipeline finding"
    )

    # maintenance with bad enum + orphan truck
    mid = _next(maint_max, "MAINT", 8)
    plan.actions.append(
        PlannedAction(
            kind="insert",
            table="maintenance_records",
            key={"maintenance_id": mid},
            row={
                "maintenance_id": mid,
                "truck_id": ORPHAN,
                "maintenance_date": "2024-01-01",
                "maintenance_type": "NOT_A_TYPE",
                "odometer_reading": "1000",
                "labor_hours": "1.0",
                "labor_cost": "100.00",
                "parts_cost": "50.00",
                "total_cost": "150.00",
                "facility_location": "Sample",
                "downtime_hours": "1.0",
                "service_description": "synthetic bad data",
                "loaded_at": LOADED_AT,
            },
        )
    )
    plan.notes.append("orphan truck_id + bad maintenance_type; pipeline finding")
    return plan


def run(
    settings: Settings,
    mysql_conn: Connection,
    mongo_db: Database,
    *,
    seed: int | None = None,
    scale: str | None = None,
) -> list[Change]:
    """Build + execute bad-data plan (execution errors are pipeline findings)."""
    from generators.scenarios.base import gather_snapshot

    snapshot = gather_snapshot(mysql_conn, mongo_db)
    plan = build_plan(settings, snapshot, seed=seed, scale=scale)
    return execute(plan, mysql_conn, mongo_db)
