"""Exercise incremental load extraction through the sales mart on disposable data."""

from __future__ import annotations

import shutil
from dataclasses import replace
from decimal import Decimal

import pytest
from dbt.cli.main import dbtRunner
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from scripts import ingestion, load_fixtures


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
