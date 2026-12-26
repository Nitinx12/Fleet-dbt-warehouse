"""Ingestion writes fixture rows and contract keys into bronze."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

from scripts import ingestion, load_fixtures
from scripts.ingestion import Source, _ensure_bronze_primary_key


@pytest.mark.parametrize("load_type", ["FULL", "INCREMENTAL"])
def test_replay_preserves_ingestion_time(
    postgres_engine: Engine, load_type: str
) -> None:
    """Preserve unchanged keys, replace changed values and retain mode-specific membership."""
    pg = postgres_engine
    spec = _source(
        f"replay_{uuid4().hex[:12]}", load_type=load_type, pk=("contract_id",)
    )
    ingestion._ensure_bronze(pg, spec, dict.fromkeys(spec.columns, "text"))
    first = [
        {"contract_id": key, "other_id": None}
        for key in ("unchanged", "edited", "absent")
    ]

    def observed() -> dict[str, tuple[str | None, datetime]]:
        with pg.connect() as connection:
            rows = connection.execute(
                text(
                    f"select contract_id, other_id, _ingested_at from bronze.{spec.target}"
                )
            )
            return {key: (value, stamp) for key, value, stamp in rows}

    ingestion._write_bronze(pg, spec, first)
    before = observed()
    second = [first[0], dict(first[1], other_id="new")]
    ingestion._write_bronze(pg, spec, second)
    after = observed()
    assert after["unchanged"] == before["unchanged"]
    assert after["edited"][0] == "new" and after["edited"][1] > before["edited"][1]
    assert ("absent" in after) == (load_type == "INCREMENTAL")
    ingestion._write_bronze(pg, spec, second)
    assert observed() == after


def _source(
    target: str,
    *,
    load_type: str = "INCREMENTAL",
    cursor: str | None = "updated_at",
    watermark_type: str | None = "TIMESTAMP",
    columns: tuple[str, ...] = ("contract_id", "other_id"),
    pk: tuple[str, ...] = ("contract_id",),
) -> Source:
    """Return the minimum source specification for a bronze write."""
    return Source(
        source_table_id=1,
        system="mysql",
        schema="fleet_registry",
        table="key_check",
        target=target,
        load_type=load_type,
        cursor=cursor,
        watermark_type=watermark_type,
        pk=pk,
        columns=columns,
    )


def test_bronze_primary_key_must_match_contract(postgres_engine: Engine) -> None:
    """Add a missing key and reject an incompatible existing key."""
    suffix = uuid4().hex[:12]
    matching = _source(f"audit_key_match_{suffix}")
    mismatched = _source(f"audit_key_mismatch_{suffix}")

    with postgres_engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(
                text(
                    f"CREATE TABLE bronze.{matching.target} "
                    "(contract_id text NOT NULL, other_id text NOT NULL)"
                )
            )
            _ensure_bronze_primary_key(connection, matching)
            key_columns = (
                connection.execute(
                    text(
                        "SELECT a.attname "
                        "FROM pg_index i "
                        "JOIN pg_class c ON c.oid = i.indrelid "
                        "JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "JOIN unnest(i.indkey) WITH ORDINALITY AS k(attnum, position) ON TRUE "
                        "JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum "
                        "WHERE i.indisprimary AND n.nspname = 'bronze' "
                        "AND c.relname = :table "
                        "ORDER BY k.position"
                    ),
                    {"table": matching.target},
                )
                .scalars()
                .all()
            )
            assert key_columns == ["contract_id"]

            connection.execute(
                text(
                    f"CREATE TABLE bronze.{mismatched.target} "
                    "(contract_id text NOT NULL, other_id text PRIMARY KEY)"
                )
            )
            with pytest.raises(ValueError, match="does not match contract key"):
                _ensure_bronze_primary_key(connection, mismatched)
        finally:
            transaction.rollback()


def test_fixture_rows_land_in_bronze(postgres_engine: Engine) -> None:
    """Fixture-mode rows go through the same bronze write path as sources."""
    spec = _source(
        "fixture_drivers",
        load_type="FULL",
        cursor=None,
        watermark_type=None,
        columns=("driver_id", "display_name"),
        pk=("driver_id",),
    )
    rows = [
        {"driver_id": "d1", "display_name": "Ada"},
        {"driver_id": "d2", "display_name": "Lin"},
    ]
    types = {"driver_id": "text", "display_name": "text"}

    ingestion._ensure_bronze(postgres_engine, spec, types)

    assert ingestion._write_bronze(postgres_engine, spec, rows) == 2
    assert ingestion._count_bronze(postgres_engine, spec) == 2
    with postgres_engine.connect() as connection:
        driver_ids = connection.execute(
            text("SELECT driver_id FROM bronze.fixture_drivers ORDER BY driver_id")
        ).scalars()
    assert driver_ids.all() == ["d1", "d2"]


def test_empty_full_extract_keeps_bronze(postgres_engine: Engine) -> None:
    """A full load with an empty extract must not clear the landing table."""
    pg = postgres_engine
    spec = _source(
        f"empty_full_{uuid4().hex[:12]}",
        load_type="FULL",
        cursor=None,
        watermark_type=None,
    )
    ingestion._ensure_bronze(pg, spec, dict.fromkeys(spec.columns, "text"))
    ingestion._write_bronze(pg, spec, [{"contract_id": "keep", "other_id": "value"}])

    assert ingestion._write_bronze(pg, spec, []) == 0
    assert ingestion._count_bronze(pg, spec) == 1
    with pg.connect() as connection:
        value = connection.execute(
            text(f"SELECT other_id FROM bronze.{spec.target}")
        ).scalar_one()
    assert value == "value"


def test_confirmed_source_deletes_are_audited_and_guarded_as_one_batch(
    postgres_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject all pending deletes when any source crosses the table limit."""
    pg = postgres_engine
    mysql = _source("hard_delete_mysql")
    mongo = replace(_source("hard_delete_mongo", load_type="FULL"), system="mongo")
    keys = {(str(index),) for index in range(20)}
    for spec in (mysql, mongo):
        ingestion._ensure_bronze(pg, spec, dict.fromkeys(spec.columns, "text"))
        ingestion._write_bronze(
            pg, spec, [{"contract_id": key, "other_id": None} for (key,) in keys]
        )

    ingestion._ensure_registry(pg, [])
    batch = ingestion._start_batch(pg, "confirmed_source_deletes")
    removed = {("0",)}
    monkeypatch.delenv("INGEST_MAX_DELETE_PCT", raising=False)
    try:
        with pytest.raises(ValueError, match="hard_delete_mongo.*delete limit"):
            ingestion._apply_source_deletions(
                pg, batch, [(mysql, removed), (mongo, removed | {("1",)})]
            )
        assert all(ingestion._count_bronze(pg, spec) == 20 for spec in (mysql, mongo))
        with pg.connect() as connection:
            assert (
                connection.execute(
                    text(
                        "select count(*) from audit.source_key_deletions where batch_id = :id"
                    ),
                    {"id": batch},
                ).scalar_one()
                == 0
            )

        assert ingestion._apply_source_deletions(pg, batch, [(mysql, removed)]) == 1
        monkeypatch.setenv("INGEST_MAX_DELETE_PCT", "10")
        deletions = [(mysql, removed), (mongo, removed | {("1",)})]
        assert ingestion._apply_source_deletions(pg, batch, deletions) == 2
        assert ingestion._apply_source_deletions(pg, batch, deletions) == 0
        with pg.connect() as connection:
            observed = connection.execute(
                text(
                    "select landing_table, business_key from audit.source_key_deletions "
                    "where batch_id = :id order by landing_table, business_key"
                ),
                {"id": batch},
            ).all()
        assert observed == [
            (mongo.target, {"contract_id": "0"}),
            (mongo.target, {"contract_id": "1"}),
            (mysql.target, {"contract_id": "0"}),
        ]
        assert [ingestion._count_bronze(pg, spec) for spec in (mysql, mongo)] == [
            19,
            18,
        ]
    finally:
        ingestion._finish_batch(pg, batch, "FAILED")


@pytest.mark.parametrize(
    "violation", ["duplicate primary key", "actual_distance_miles"]
)
def test_a_later_source_rejection_preserves_every_checkpoint(
    postgres_engine: Engine, monkeypatch: pytest.MonkeyPatch, violation: str
) -> None:
    """Reject invalid extracts before writing them and keep the batch checkpoints intact."""
    pg = postgres_engine
    fixtures = {
        name: load_fixtures._read_fixture(
            load_fixtures.SAMPLES_DIR / f"mysql__{name}.sample.json"
        )
        for name in ("loads", "trips")
    }
    suffix = uuid4().hex[:12]
    contracts = [
        dict(
            fixture.contract,
            source=f"mysql.case_{suffix}.{name}",
            landing_table=f"bronze.mysql__{name}_{suffix}",
        )
        for name, fixture in fixtures.items()
    ]
    loads, trips = ingestion._ensure_registry(pg, contracts)
    original = date(2026, 1, 1)
    candidate = date(2026, 1, 3)
    prior = ingestion._start_batch(pg, f"prior_{uuid4().hex[:12]}")
    for spec in (loads, trips):
        ingestion._advance_watermark(pg, spec, prior, original.isoformat())
    ingestion._finish_batch(pg, prior, "SUCCEEDED")

    load = dict(fixtures["loads"].rows[0], load_date=candidate)
    trip = dict(fixtures["trips"].rows[0], dispatch_date=candidate)
    invalid = (
        [trip, trip.copy()]
        if violation == "duplicate primary key"
        else [dict(trip, actual_distance_miles=-1)]
    )
    extracts = {"loads": [load], "trips": invalid}
    monkeypatch.setattr(ingestion, "CHUNK_SIZE", 1)
    monkeypatch.setattr(ingestion.audit, "get_postgres_engine", lambda: pg)
    monkeypatch.setattr(
        ingestion,
        "_extract_mysql",
        lambda _mysql, spec, _lower, _window: (candidate, extracts[spec.table]),
    )
    monkeypatch.setattr(
        ingestion, "_column_types", lambda _mysql, spec: fixtures[spec.table].types
    )
    monkeypatch.setattr(
        ingestion, "_count_mysql", lambda _mysql, spec: len(extracts[spec.table])
    )
    monkeypatch.setattr(ingestion, "_confirmed_missing_keys", lambda *_a: set())
    monkeypatch.setattr(ingestion, "_log_recon", lambda *_a: None)
    run = f"invalid_{uuid4().hex[:12]}"
    batch = ingestion._start_batch(pg, run)
    try:
        ingestion._ingest_one(pg, None, None, loads, batch, run)
        with pytest.raises(ValueError, match=violation):
            ingestion._ingest_one(pg, None, None, trips, batch, run)
        assert [ingestion._watermark(pg, spec) for spec in (loads, trips)] == [
            original.isoformat()
        ] * 2
        with pg.connect() as connection:
            assert (
                connection.execute(
                    text("select to_regclass(:table)"),
                    {"table": f"bronze.{trips.target}"},
                ).scalar_one()
                is None
            )
            assert (
                connection.execute(
                    text(
                        "select count(*) from control.watermark_history where batch_id = :id"
                    ),
                    {"id": batch},
                ).scalar_one()
                == 0
            )
    finally:
        ingestion._finish_batch(pg, batch, "FAILED")

    extracts["trips"] = [trip]
    retry = ingestion._start_batch(pg, run)
    try:
        assert retry == batch
        for spec in (loads, trips):
            ingestion._ingest_one(pg, None, None, spec, retry, run)
        assert [ingestion._watermark(pg, spec) for spec in (loads, trips)] == [
            original.isoformat()
        ] * 2
        ingestion._finalize_ingestion(pg, None, None, (loads, trips), retry)
        assert [ingestion._watermark(pg, spec) for spec in (loads, trips)] == [
            candidate.isoformat()
        ] * 2
    finally:
        ingestion._finish_batch(pg, retry, "SUCCEEDED")
