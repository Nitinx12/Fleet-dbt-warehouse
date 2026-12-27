"""Exercise incremental load extraction through the sales mart on disposable data."""

from __future__ import annotations

import shutil
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from dbt.cli.main import dbtRunner
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from scripts import ingestion, load_fixtures


def _project(
    path: Path, monkeypatch: pytest.MonkeyPatch, pg: Engine, prefix: str
) -> None:
    dbt_dir = load_fixtures.ROOT / "dbt"
    for directory in ("models", "macros"):
        shutil.copytree(dbt_dir / directory, path / directory)
    for filename in ("profiles.yml", "dbt_project.yml"):
        shutil.copy(dbt_dir / filename, path / filename)
    monkeypatch.setenv("PG_DBNAME", pg.url.database)
    monkeypatch.setenv("DBT_SCHEMA_PREFIX", prefix)
    monkeypatch.setenv("DBT_SEND_ANONYMOUS_USAGE_STATS", "false")


def _run_models(project: Path, *selectors: str) -> None:
    result = dbtRunner().invoke(
        [
            "run",
            "--project-dir",
            str(project),
            "--profiles-dir",
            str(project),
            "--target",
            "ci",
            "--select",
            *selectors,
        ]
    )
    assert result.success, result.exception or result.result


@pytest.fixture(scope="module")
def sales_after_changes(
    postgres_engine: Engine, tmp_path_factory: pytest.TempPathFactory
) -> dict[int, tuple[int, Decimal]]:
    """Build the real mart from two extraction windows sharing one checkpoint."""
    pg = postgres_engine
    assert pg.url.database and pg.url.database.startswith("fleet_it_")
    fixtures = [
        load_fixtures._read_fixture(path)
        for path in sorted(load_fixtures.SAMPLES_DIR.glob("*.sample.json"))
    ]
    load_fixtures._expand_fixtures(fixtures)
    for fixture in fixtures:
        load_fixtures._land_fixture(pg, fixture)
    loads = next(f for f in fixtures if f.spec.table == "loads")
    (registered,) = ingestion._ensure_registry(pg, [loads.contract])
    spec = replace(registered, schema="main")
    batch = ingestion._start_batch(pg, "cdc_mart_regression")

    # SQLite accepts the MySQL extractor's quoted identifiers and bound dates.
    source = create_engine("sqlite://")
    columns = ", ".join(spec.columns)
    params = ", ".join(f":{col}" for col in spec.columns)
    insert = text(f"insert into loads ({columns}) values ({params})")
    template = loads.rows[0]

    def land_window() -> None:
        upper, rows = ingestion._extract_mysql(
            source, spec, ingestion._watermark(pg, spec)
        )
        ingestion._write_bronze(pg, spec, rows)
        ingestion._advance_watermark(pg, spec, batch, ingestion._watermark_text(upper))

    # This selection uses only project macros. Keep dbt artifacts local to the test.
    project = tmp_path_factory.mktemp("cdc_dbt")
    dbt_dir = load_fixtures.ROOT / "dbt"
    for directory in ("models", "macros"):
        shutil.copytree(dbt_dir / directory, project / directory)
    for filename in ("profiles.yml", "dbt_project.yml"):
        shutil.copy(dbt_dir / filename, project / filename)

    def build_sales() -> dict[int, tuple[int, Decimal]]:
        result = dbtRunner().invoke(
            [
                "run",
                "--project-dir",
                str(project),
                "--profiles-dir",
                str(project),
                "--target",
                "ci",
                "--select",
                "+mart_sales_daily",
            ]
        )
        assert result.success, result.exception or result.result
        with pg.connect() as conn:
            rows = conn.execute(
                text(
                    "select load_date_key, loads_count, revenue from ci_cdc_marts.mart_sales_daily "
                    "where load_date_key in (20190501, 20190515)"
                )
            )
            return {day: (count, revenue) for day, count, revenue in rows}

    try:
        with source.begin() as conn:
            conn.execute(text(f"create table loads ({columns}, primary key (load_id))"))
            conn.execute(
                insert,
                [
                    dict(
                        template, load_id="cdc-old", load_date="2019-05-01", revenue=100
                    ),
                    dict(
                        template,
                        load_id="cdc-on-time",
                        load_date="2019-05-15",
                        revenue=200,
                    ),
                ],
            )
        with pytest.MonkeyPatch.context() as env:
            env.setenv("PG_DBNAME", pg.url.database)
            env.setenv("DBT_SCHEMA_PREFIX", "ci_cdc")
            env.setenv("DBT_SEND_ANONYMOUS_USAGE_STATS", "false")
            land_window()
            assert ingestion._watermark(pg, spec) == "2019-05-15"
            with source.begin() as conn:
                conn.execute(
                    text("update loads set revenue = 125 where load_id = 'cdc-old'")
                )
                conn.execute(
                    insert,
                    dict(
                        template, load_id="cdc-late", load_date="2019-05-15", revenue=75
                    ),
                )
            land_window()
            ingestion._finish_batch(pg, batch, "SUCCEEDED")
            return build_sales()
    finally:
        source.dispose()


def test_old_load_update_reaches_sales_mart(sales_after_changes: dict) -> None:
    """A correction at the first day of the overlap changes the old sales grain."""
    assert sales_after_changes[20190501] == (1, Decimal(125))


def test_same_watermark_date_reaches_sales_mart(sales_after_changes: dict) -> None:
    """A second load on the checkpoint date increases both count and revenue."""
    assert sales_after_changes[20190515] == (2, Decimal(275))


def test_silver_protects_driver_and_fuel_pii_before_gold_joins(
    postgres_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Protect the materialized fields while keeping the downstream driver and cost joins."""
    pg = postgres_engine
    fixtures = [
        load_fixtures._read_fixture(path)
        for path in sorted(load_fixtures.SAMPLES_DIR.glob("*.sample.json"))
    ]
    load_fixtures._expand_fixtures(fixtures)
    for fixture in fixtures:
        load_fixtures._land_fixture(pg, fixture)
    by_table = {fixture.spec.table: fixture for fixture in fixtures}
    drivers = by_table["drivers"]
    fuel = by_table["fuel_purchases"]
    with pg.connect() as conn:
        birthday, future = conn.execute(
            text("select (current_date - interval '30 years')::date, current_date + 1")
        ).one()
    driver = dict(
        drivers.rows[0],
        driver_id="pii-demo",
        license_number=" ab-123 ",
        date_of_birth=birthday,
    )
    ingestion._write_bronze(
        pg,
        drivers.spec,
        [
            driver,
            dict(
                driver,
                driver_id="pii-unknown",
                date_of_birth=future,
                license_number=" ",
            ),
        ],
        replace_snapshot=False,
    )
    cards = {
        "pii-long": " 12345678 ",
        "pii-short": "1234",
        "pii-blank": " ",
        "pii-null": None,
    }
    sample = dict(fuel.rows[0], driver_id="pii-demo", total_cost=100)
    ingestion._write_bronze(
        pg,
        fuel.spec,
        [
            dict(sample, fuel_purchase_id=key, fuel_card_number=card)
            for key, card in cards.items()
        ],
    )
    _project(tmp_path, monkeypatch, pg, "ci_pii")
    monkeypatch.setenv("GOLD_PII_SALT", "fixture-only")
    _run_models(tmp_path, "+mart_driver_scorecard_monthly")

    with pg.connect() as conn:
        assert (
            conn.execute(
                text(
                    "select count(*) from information_schema.columns where table_schema = 'ci_pii_silver' "
                    "and (table_name, column_name) in (('drivers','license_number'), ('drivers','date_of_birth'), "
                    "('fuel_purchases','fuel_card_number'))"
                )
            ).scalar_one()
            == 0
        )
        assert conn.execute(
            text(
                "select s.age_band, g.age_band, g.age_years, s.license_number_hash = g.license_number_hash, "
                "s.license_number_hash = encode(sha256(convert_to('AB123fixture-only', 'UTF8')), 'hex') "
                "from ci_pii_silver.drivers s join ci_pii_gold.dim_drivers g using (driver_id) "
                "where driver_id = 'pii-demo'"
            )
        ).one() == ("25-34", "25-34", 30, True, True)
        assert conn.execute(
            text(
                "select age_band, license_number_hash from ci_pii_silver.drivers where driver_id = 'pii-unknown'"
            )
        ).one() == ("Unknown", None)
        observed = conn.execute(
            text(
                "select s.fuel_purchase_id, s.fuel_card_masked, g.fuel_card_masked "
                "from ci_pii_silver.fuel_purchases s join ci_pii_gold.fct_fleet_events g "
                "on s.fuel_purchase_id = g.source_record_id and g.event_category = 'Fuel' "
                "join ci_pii_gold.dim_drivers d using (driver_key) where d.driver_id = 'pii-demo'"
            )
        )
        assert {key: (s, g) for key, s, g in observed} == {
            "pii-long": ("****5678", "****5678"),
            "pii-short": ("****", "****"),
            "pii-blank": (None, None),
            "pii-null": (None, None),
        }
        assert conn.execute(
            text(
                "select sum(fuel_purchases_count), sum(fuel_cost) from ci_pii_marts.mart_driver_scorecard_monthly "
                "where driver_id = 'pii-demo'"
            )
        ).one() == (len(cards), Decimal(100 * len(cards)))


def test_multi_trip_equipment_marts_keep_each_trip_and_remove_old_groups(
    postgres_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A shipment contributes each trip to its own dispatch day and equipment."""
    pg = postgres_engine
    fixtures = {
        fixture.spec.table: fixture
        for fixture in (
            load_fixtures._read_fixture(path)
            for path in sorted(load_fixtures.SAMPLES_DIR.glob("*.sample.json"))
        )
    }
    load_fixtures._expand_fixtures(list(fixtures.values()))
    for fixture in fixtures.values():
        load_fixtures._land_fixture(pg, fixture)
    loads = fixtures["loads"]
    trips = fixtures["trips"]
    load = dict(
        loads.rows[0], load_id="equipment-multi", load_date="2019-07-01", revenue=400
    )
    tractor_a, tractor_b = [r["truck_id"] for r in fixtures["trucks"].rows[:2]]
    trailer_a, trailer_b = [r["trailer_id"] for r in fixtures["trailers"].rows[:2]]
    first = dict(
        trips.rows[0],
        load_id=load["load_id"],
        trip_id="equipment-trip-a",
        truck_id=tractor_a,
        trailer_id=trailer_a,
        dispatch_date="2019-07-01",
        actual_distance_miles=110,
        fuel_gallons_used=11,
    )
    second = dict(
        first,
        trip_id="equipment-trip-b",
        truck_id=tractor_b,
        trailer_id=trailer_b,
        dispatch_date="2019-07-02",
        actual_distance_miles=230,
        fuel_gallons_used=23,
    )
    ingestion._write_bronze(pg, loads.spec, [load])
    ingestion._write_bronze(pg, trips.spec, [first, second])
    _project(tmp_path, monkeypatch, pg, "ci_trips")

    def check(expect_util: set[tuple], expect_cost: set[tuple]) -> datetime:
        _run_models(tmp_path, "+assert_marts_reconcile_to_facts")
        with pg.connect() as conn:
            util = conn.execute(
                text(
                    "select dispatch_date_key, truck_id, trailer_id, trips_count, distance_miles, fuel_gallons_used "
                    "from ci_trips_marts.mart_equipment_utilization_daily "
                    "where dispatch_date_key in (20190701, 20190702)"
                )
            )
            assert {tuple(row) for row in util} == expect_util
            cost = conn.execute(
                text(
                    "select truck_id, trips_count, distance_miles, mpg_gallons "
                    "from ci_trips_marts.mart_truck_cost_monthly where month_key = 201907"
                )
            )
            assert {tuple(row) for row in cost} == expect_cost
            assert conn.execute(
                text(
                    "select loads_count, revenue from ci_trips_marts.mart_sales_daily where load_date_key = 20190701"
                )
            ).one() == (1, Decimal(400))
            assert (
                conn.execute(
                    text(
                        "select count(*) from ci_trips_marts.assert_marts_reconcile_to_facts"
                    )
                ).scalar_one()
                == 0
            )
            return conn.execute(
                text(
                    "select mart_loaded_at from ci_trips_marts.mart_equipment_utilization_daily "
                    "where dispatch_date_key = 20190701"
                )
            ).scalar_one()

    first_row = (20190701, tractor_a, trailer_a, 1, 110, Decimal(11))
    first_publish = check(
        {first_row, (20190702, tractor_b, trailer_b, 1, 230, Decimal(23))},
        {(tractor_a, 1, 110, Decimal(11)), (tractor_b, 1, 230, Decimal(23))},
    )
    ingestion._write_bronze(
        pg, trips.spec, [dict(second, truck_id=tractor_a, trailer_id=trailer_a)]
    )
    second_publish = check(
        {first_row, (20190702, tractor_a, trailer_a, 1, 230, Decimal(23))},
        {(tractor_a, 2, 340, Decimal(34))},
    )
    assert second_publish == first_publish


def test_source_deletions_reach_incremental_marts(
    postgres_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Remove obsolete groups, recalculate costs, and retain surviving shipments."""
    pg = postgres_engine
    fixtures = [
        load_fixtures._read_fixture(path)
        for path in sorted(load_fixtures.SAMPLES_DIR.glob("*.sample.json"))
    ]
    load_fixtures._expand_fixtures(fixtures)
    for fixture in fixtures:
        load_fixtures._land_fixture(pg, fixture)
    by_table = {fixture.spec.table: fixture for fixture in fixtures}
    loads = by_table["loads"]
    customers = by_table["customers"]
    maintenance = by_table["maintenance_records"]
    trips = by_table["trips"]
    customer_id = str(loads.rows[0]["customer_id"])
    maintenance_id = str(maintenance.rows[0]["maintenance_id"])
    extra = dict(loads.rows[0], load_id="cdc-deleted", load_date="2019-06-01")
    survivor = dict(extra, load_id="cdc-survivor", load_date="2019-06-02")
    ingestion._write_bronze(pg, loads.spec, [extra, survivor])
    trip = dict(trips.rows[0], trip_id="cdc-surviving-trip", load_id=extra["load_id"])
    ingestion._write_bronze(pg, trips.spec, [trip])
    ingestion._ensure_registry(pg, [])
    batch = ingestion._start_batch(pg, "mart_source_deletion")

    _project(tmp_path, monkeypatch, pg, "ci_delete")
    monkeypatch.setenv("INGEST_MAX_DELETE_PCT", "50")

    def build_marts() -> None:
        _run_models(tmp_path, "+mart_sales_daily", "+mart_truck_cost_monthly")

    def scalar(query: str, params: dict[str, str] | None = None) -> object:
        with pg.connect() as connection:
            return connection.execute(text(query), params or {}).scalar_one()

    sales = "select count(*) from ci_delete_marts.mart_sales_daily where load_date_key = 20190601"
    cost = "select sum(maintenance_cost) from ci_delete_marts.mart_truck_cost_monthly"
    try:
        build_marts()
        assert scalar(sales) == 1
        before = scalar(cost)
        deleted_cost = scalar(
            "select event_cost from ci_delete_gold.fct_fleet_events "
            "where event_category = 'Maintenance' and source_record_id = :key",
            {"key": maintenance_id},
        )
        assert isinstance(before, Decimal) and isinstance(deleted_cost, Decimal)

        assert (
            ingestion._apply_source_deletions(
                pg,
                batch,
                [
                    (loads.spec, {("cdc-deleted",)}),
                    (customers.spec, {(customer_id,)}),
                    (maintenance.spec, {(maintenance_id,)}),
                ],
            )
            == 3
        )
        build_marts()
        assert scalar(sales) == 0
        assert scalar(cost) == before - deleted_cost
        assert (
            scalar(
                "select count(*) from ci_delete_silver.customers where customer_id = :key",
                {"key": customer_id},
            )
            == 0
        )
        assert (
            scalar(
                "select count(*) from ci_delete_gold.fct_fleet_events "
                "where event_category = 'Maintenance' and source_record_id = :key",
                {"key": maintenance_id},
            )
            == 0
        )
        assert (
            scalar(
                "select count(*) from ci_delete_gold.fct_shipments "
                "where load_id = 'cdc-survivor' and customer_key = md5('-1')"
            )
            == 1
        )
        assert (
            scalar(
                "select count(*) from ci_delete_silver.loads "
                "where load_id = 'cdc-survivor' and customer_id is null"
            )
            == 1
        )
        assert (
            scalar(
                "select actual_distance_miles from ci_delete_gold.fct_shipments "
                "where trip_id = 'cdc-surviving-trip' and load_id is null"
            )
            == trip["actual_distance_miles"]
        )
    finally:
        ingestion._finish_batch(pg, batch, "SUCCEEDED")
