"""daily scenario: a normal day — new rows, some updates, a few deletes."""

from __future__ import annotations

import random
from decimal import Decimal
from typing import Any

from pymongo.database import Database
from pymysql.connections import Connection

from generators.config import guards
from generators.config.settings import Settings
from generators.core import dates, names
from generators.core.changes import Change
from generators.core.fake_values import fake_fuel_card_number
from generators.core.ids import format_id, parse_id
from generators.core.rng import child_rng
from generators.scenarios.base import (
    PlannedAction,
    ScenarioPlan,
    SourceSnapshot,
    execute,
)
from generators.sources.mongo import maintenance_records
from generators.sources.mysql import customers, fuel_purchases, loads, trips

SCENARIO = "daily"
LOADED_AT = "1970-01-01T00:00:00Z"
# one trip + two delivery events + two fuel purchases per new load (synthetic ratios)
EVENTS_PER_LOAD = 2
FUEL_PER_LOAD = 2


def _next(existing: str | None, number_offset: int, width: int, prefix: str) -> str:
    """Next id from a max id + offset."""
    if existing:
        pfx, num, w = parse_id(existing)
        return format_id(pfx or prefix, num + number_offset, w)
    return format_id(prefix, number_offset, width)


def _pick(rng: random.Random, items: list[str]) -> str | None:
    """Deterministic choice; None if empty."""
    return rng.choice(items) if items else None


def _money(rng: random.Random, lo: int, hi: int) -> Decimal:
    """Two-decimal money."""
    return Decimal(rng.randint(lo * 100, hi * 100)) / Decimal(100)


def build_plan(
    settings: Settings,
    snapshot: SourceSnapshot,
    *,
    seed: int | None = None,
    scale: str | None = None,
    late_arriving: bool = False,
) -> ScenarioPlan:
    """Build a daily plan from a read-only snapshot; no database."""
    seed = settings.default_seed if seed is None else seed
    scale = settings.check_scale(scale or settings.default_scale)
    n_loads = settings.new_loads(scale)
    plan = ScenarioPlan(scenario=SCENARIO, seed=seed, scale=scale)

    rng_cust = child_rng(seed, "daily.customers")
    rng_maint = child_rng(seed, "daily.maintenance")
    rng_loads = child_rng(seed, "daily.loads")

    # ---- customers ----
    cust_max = snapshot.state("customers").max_id
    cust_total = snapshot.state("customers").count
    new_customer_ids: list[str] = []
    for i in range(settings.customers_new):
        cid = _next(cust_max, i + 1, customers.ID_WIDTH, customers.ID_PREFIX)
        new_customer_ids.append(cid)
        plan.actions.append(
            _planned_insert(
                "customers", {customers.KEY: cid}, _new_customer(rng_cust, cid)
            )
        )

    # delete only unreferenced customers; exclude any we update
    deletable = sorted(set(snapshot.unreferenced_customer_ids))
    n_del_cust = min(settings.customers_deleted, len(deletable))
    _check_delete(settings, "customers", n_del_cust, cust_total)
    deleted_customers = (
        sorted(rng_cust.sample(deletable, n_del_cust)) if n_del_cust else []
    )
    for cid in deleted_customers:
        plan.actions.append(_planned_delete("customers", {customers.KEY: cid}))

    # update customers (existing, not deleted, not newly inserted)
    updatable_cust = [
        c for c in sorted(snapshot.customer_ids) if c not in set(deleted_customers)
    ]
    n_upd_cust = min(settings.customers_updated, len(updatable_cust))
    for cid in (
        sorted(rng_cust.sample(updatable_cust, n_upd_cust)) if n_upd_cust else []
    ):
        plan.actions.append(
            _planned_update(
                "customers",
                {customers.KEY: cid},
                {"annual_revenue_potential": rng_cust.randint(100_000, 50_000_000)},
            )
        )

    # references for new loads: existing + newly inserted customers, minus deleted
    ref_customers = [
        c
        for c in (sorted(snapshot.customer_ids) + new_customer_ids)
        if c not in set(deleted_customers)
    ]
    ref_routes = sorted(snapshot.route_ids)
    ref_drivers = sorted(snapshot.driver_ids)
    ref_trucks = sorted(snapshot.truck_ids)
    ref_trailers = sorted(snapshot.trailer_ids)
    ref_facilities = sorted(snapshot.facility_ids)

    # ---- new loads + trips + delivery events + fuel purchases ----
    load_max = snapshot.state("loads").max_id
    trip_max = snapshot.state("trips").max_id
    fuel_max = snapshot.state("fuel_purchases").max_id
    event_max = snapshot.state("delivery_events").max_id
    load_date = dates.watermark_safe_date(
        snapshot.max_cursor("loads"),
        late_arriving=late_arriving,
        floor=snapshot.watermark_for("loads"),
    )
    dispatch_date = dates.watermark_safe_date(
        snapshot.max_cursor("trips"),
        late_arriving=late_arriving,
        floor=snapshot.watermark_for("trips"),
    )
    purchase_dt = dates.watermark_safe_datetime(
        snapshot.max_cursor("fuel_purchases"),
        late_arriving=late_arriving,
        floor=snapshot.watermark_for("fuel_purchases"),
    )
    scheduled_dt = dates.watermark_safe_datetime(
        snapshot.max_cursor("delivery_events"),
        late_arriving=late_arriving,
        floor=snapshot.watermark_for("delivery_events"),
    )
    purchase_str = dates.format_datetime_utc(purchase_dt)
    scheduled_str = dates.format_datetime_utc(scheduled_dt)

    trip_seq = fuel_seq = event_seq = 0
    for i in range(n_loads):
        load_id = _next(load_max, i + 1, loads.ID_WIDTH, loads.ID_PREFIX)
        cust = _pick(rng_loads, ref_customers)
        route = _pick(rng_loads, ref_routes)
        if cust is None or route is None:
            plan.notes.append("no customer/route reference available; skipped new load")
            continue
        revenue = _money(rng_loads, 500, 5000)
        plan.actions.append(
            _planned_insert(
                "loads",
                {loads.KEY: load_id},
                {
                    loads.KEY: load_id,
                    "customer_id": cust,
                    "route_id": route,
                    "load_date": dates.format_date(load_date),
                    "load_type": rng_loads.choice(loads.LOAD_TYPES),
                    "weight_lbs": rng_loads.randint(5000, 45000),
                    "pieces": rng_loads.randint(1, 30),
                    "revenue": str(revenue),
                    "fuel_surcharge": str(_money(rng_loads, 0, 200)),
                    "accessorial_charges": rng_loads.randint(0, 500),
                    "load_status": rng_loads.choice(loads.LOAD_STATUSES),
                    "booking_type": rng_loads.choice(loads.BOOKING_TYPES),
                    "loaded_at": loads.LOADED_AT,
                },
            )
        )

        # trip
        trip_seq += 1
        trip_id = _next(trip_max, trip_seq, trips.ID_WIDTH, trips.ID_PREFIX)
        distance = rng_loads.randint(50, 800)
        duration = Decimal(distance) / Decimal(50)
        gallons = (Decimal(distance) / Decimal(8)).quantize(Decimal("0.0001"))
        if gallons <= 0:
            gallons = Decimal("1.0000")
        avg_mpg = (Decimal(distance) / gallons).quantize(Decimal("0.01"))
        idle = (duration / Decimal(4)).quantize(Decimal("0.0001"))
        plan.actions.append(
            _planned_insert(
                "trips",
                {trips.KEY: trip_id},
                {
                    trips.KEY: trip_id,
                    "load_id": load_id,
                    "driver_id": _pick(rng_loads, ref_drivers),
                    "truck_id": _pick(rng_loads, ref_trucks),
                    "trailer_id": _pick(rng_loads, ref_trailers),
                    "dispatch_date": dates.format_date(dispatch_date),
                    "actual_distance_miles": distance,
                    "actual_duration_hours": str(duration.quantize(Decimal("0.0001"))),
                    "fuel_gallons_used": str(gallons),
                    "average_mpg": str(avg_mpg),
                    "idle_time_hours": str(idle),
                    "trip_status": rng_loads.choice(trips.TRIP_STATUSES),
                    "loaded_at": trips.LOADED_AT,
                },
            )
        )

        # delivery events (string values)
        for e in range(EVENTS_PER_LOAD):
            event_seq += 1
            event_id = _next(event_max, event_seq, 8, "EVT")
            fac = _pick(rng_loads, ref_facilities)
            sched = _bump_minutes(scheduled_str, e * 60 + (trip_seq % 30))
            plan.actions.append(
                _planned_insert(
                    "delivery_events",
                    {"event_id": event_id},
                    {
                        "event_id": event_id,
                        "load_id": load_id,
                        "trip_id": trip_id,
                        "event_type": "Pickup" if e == 0 else "Delivery",
                        "facility_id": fac,
                        "scheduled_datetime": sched,
                        "actual_datetime": _bump_minutes(sched, 10),
                        "detention_minutes": str(rng_loads.randint(0, 30)),
                        "on_time_flag": rng_loads.choice(["True", "False"]),
                        "location_city": names.city(rng_loads),
                        "location_state": names.state(rng_loads),
                        "loaded_at": LOADED_AT,
                    },
                )
            )

        # fuel purchases
        for f in range(FUEL_PER_LOAD):
            fuel_seq += 1
            fuel_id = _next(
                fuel_max, fuel_seq, fuel_purchases.ID_WIDTH, fuel_purchases.ID_PREFIX
            )
            gal = Decimal(rng_loads.randint(500, 2000)) / Decimal(100)
            price = Decimal(rng_loads.randint(200, 500)) / Decimal(100)
            total = (gal * price).quantize(Decimal("0.01"))
            plan.actions.append(
                _planned_insert(
                    "fuel_purchases",
                    {fuel_purchases.KEY: fuel_id},
                    {
                        fuel_purchases.KEY: fuel_id,
                        "trip_id": trip_id,
                        "truck_id": _pick(rng_loads, ref_trucks),
                        "driver_id": _pick(rng_loads, ref_drivers),
                        "purchase_date": _bump_minutes(
                            purchase_str.replace("T", " "), f * 30 + trip_seq
                        ),
                        "location_city": names.city(rng_loads),
                        "location_state": names.state(rng_loads),
                        "gallons": str(gal),
                        "price_per_gallon": str(price),
                        "total_cost": str(total),
                        "fuel_card_number": fake_fuel_card_number(rng_loads),
                        "loaded_at": fuel_purchases.LOADED_AT,
                    },
                )
            )

    # ---- load status changes (update only; cursor NOT moved => pipeline finding) ----
    recent = sorted(snapshot.recent_load_ids)
    n_status = (len(recent) * settings.load_status_change_pct) // 100
    if n_status and recent:
        for lid in sorted(rng_loads.sample(recent, min(n_status, len(recent)))):
            plan.actions.append(
                _planned_update(
                    "loads",
                    {loads.KEY: lid},
                    {
                        "load_status": rng_loads.choice(
                            [s for s in loads.LOAD_STATUSES if s != "Completed"]
                        )
                    },
                )
            )

    # ---- maintenance records (Mongo full_replace) ----
    maint_max = snapshot.state("maintenance_records").max_id
    maint_total = snapshot.state("maintenance_records").count
    ref_trucks_m = sorted(snapshot.maintenance_truck_ids or snapshot.truck_ids)
    for i in range(settings.maintenance_new):
        mid = _next(
            maint_max,
            i + 1,
            maintenance_records.ID_WIDTH,
            maintenance_records.ID_PREFIX,
        )
        truck = _pick(rng_maint, ref_trucks_m)
        if truck is None:
            break
        labor = Decimal(rng_maint.randint(100, 5000)) / Decimal(100)
        parts = Decimal(rng_maint.randint(0, 3000)) / Decimal(100)
        total = (labor + parts).quantize(Decimal("0.01"))
        plan.actions.append(
            _planned_insert(
                "maintenance_records",
                {maintenance_records.KEY: mid},
                {
                    maintenance_records.KEY: mid,
                    "truck_id": truck,
                    "maintenance_date": dates.format_date(
                        dates.watermark_safe_date(None, anchor=load_date)
                    ),
                    "maintenance_type": rng_maint.choice(
                        maintenance_records.MAINTENANCE_TYPES
                    ),
                    "odometer_reading": str(rng_maint.randint(10_000, 500_000)),
                    "labor_hours": str(
                        Decimal(rng_maint.randint(10, 800)) / Decimal(100)
                    ),
                    "labor_cost": str(labor),
                    "parts_cost": str(parts),
                    "total_cost": str(total),
                    "facility_location": names.city(rng_maint),
                    "downtime_hours": str(
                        Decimal(rng_maint.randint(0, 400)) / Decimal(100)
                    ),
                    "service_description": "synthetic maintenance record",
                    "loaded_at": LOADED_AT,
                },
            )
        )

    maint_keys = sorted(snapshot.state("maintenance_records").keys)
    n_del_maint = min(settings.maintenance_deleted, len(maint_keys))
    _check_delete(settings, "maintenance_records", n_del_maint, maint_total)
    deleted_maint = (
        sorted(rng_maint.sample(maint_keys, n_del_maint)) if n_del_maint else []
    )
    for mid in deleted_maint:
        plan.actions.append(
            _planned_delete("maintenance_records", {maintenance_records.KEY: mid})
        )

    upd_maint = [m for m in maint_keys if m not in set(deleted_maint)]
    n_upd_maint = min(settings.maintenance_updated, len(upd_maint))
    for mid in sorted(rng_maint.sample(upd_maint, n_upd_maint)) if n_upd_maint else []:
        plan.actions.append(
            _planned_update(
                "maintenance_records",
                {maintenance_records.KEY: mid},
                {
                    "downtime_hours": str(
                        Decimal(rng_maint.randint(0, 400)) / Decimal(100)
                    )
                },
            )
        )

    return plan


def _check_delete(settings: Settings, table: str, deleting: int, total: int) -> None:
    """Enforce GEN_MAX_DELETE_PCT for this plan."""
    guards.check_delete_limit(table, deleting, total, settings.max_delete_pct)


def _planned_insert(
    table: str, key: dict[str, Any], row: dict[str, Any]
) -> PlannedAction:
    return PlannedAction(kind="insert", table=table, key=key, row=row)


def _planned_update(
    table: str, key: dict[str, Any], fields: dict[str, Any]
) -> PlannedAction:
    return PlannedAction(kind="update", table=table, key=key, fields=fields)


def _planned_delete(table: str, key: dict[str, Any]) -> PlannedAction:
    return PlannedAction(kind="delete", table=table, key=key)


def _new_customer(rng: random.Random, cid: str) -> dict[str, Any]:
    """One contract-valid customer; names obviously fake."""
    return {
        customers.KEY: cid,
        "customer_name": names.company_name(rng),
        "customer_type": rng.choice(customers.CUSTOMER_TYPES),
        "credit_terms_days": rng.choice(customers.CREDIT_TERMS),
        "primary_freight_type": rng.choice(customers.FREIGHT_TYPES),
        "account_status": rng.choice(customers.ACCOUNT_STATUSES),
        "contract_start_date": "2024-01-01",
        "annual_revenue_potential": rng.randint(100_000, 50_000_000),
        "loaded_at": customers.LOADED_AT,
    }


def _bump_minutes(ts: str, minutes: int) -> str:
    """Add minutes to a 'YYYY-MM-DD HH:MM:SS.ffffff' string (preserve format)."""
    from datetime import datetime, timedelta

    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(ts, fmt)
            return (dt + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S.%f")
        except ValueError:
            continue
    return ts


def run(
    settings: Settings,
    mysql_conn: Connection,
    mongo_db: Database,
    *,
    seed: int | None = None,
    scale: str | None = None,
) -> list[Change]:
    """Gather snapshot, build plan, execute through sources."""
    from generators.scenarios.base import gather_snapshot

    snapshot = gather_snapshot(mysql_conn, mongo_db)
    plan = build_plan(settings, snapshot, seed=seed, scale=scale)
    return execute(plan, mysql_conn, mongo_db)
