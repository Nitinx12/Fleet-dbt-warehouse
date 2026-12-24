"""Exercise report-only content reconciliation against a throwaway warehouse."""

from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from scripts import ingestion, load_fixtures


def test_reconciliation_reports_balanced_key_and_payload_drift(
    postgres_engine: Engine,
) -> None:
    """Equal counts hide a missing row, a surplus row and a changed payload."""
    pg = postgres_engine
    fixture = load_fixtures._read_fixture(
        load_fixtures.SAMPLES_DIR / "mysql__loads.sample.json"
    )
    (registered,) = ingestion._ensure_registry(pg, [fixture.contract])
    spec = replace(
        registered,
        schema="main",
        target=f"cdc_recon_{uuid4().hex[:8]}",
        columns=("load_id", "load_status"),
    )
    ingestion._ensure_bronze(pg, spec, dict.fromkeys(spec.columns, "text"))
    ingestion._write_bronze(
        pg,
        spec,
        [
            {"load_id": "same", "load_status": "old"},
            {"load_id": "extra", "load_status": "completed"},
        ],
    )
    batch = ingestion._start_batch(pg, "cdc_reconciliation")
    source = create_engine("sqlite://")
    try:
        with source.begin() as conn:
            conn.execute(
                text("create table loads (load_id text primary key, load_status text)")
            )
            conn.execute(
                text(
                    "insert into loads values ('same', 'corrected'), ('missing', 'booked')"
                )
            )
        ingestion._log_recon(pg, source, None, batch, spec, 2, 2, 0, None)
        with pg.connect() as conn:
            row = (
                conn.execute(
                    text(
                        "select * from audit.reconciliation_results where batch_id = :batch"
                    ),
                    {"batch": batch},
                )
                .mappings()
                .one()
            )
            assert row["status"] == "MISMATCH"
            assert row["source_row_count"] == row["target_row_count"] == 2
            assert row["source_checksum"] != row["target_checksum"]
            assert "missing=1, extra=1, changed=1" in row["message"]
            assert (
                conn.execute(
                    text(
                        f"select load_status from bronze.{spec.target} where load_id='same'"
                    )
                ).scalar_one()
                == "old"
            )
        # A failed scan has no key-set conclusion.
        ingestion._log_recon(
            pg, source, None, batch, replace(spec, table="absent"), 2, 2, 0, None
        )
        with pg.connect() as conn:
            assert (
                conn.execute(
                    text(
                        "select count(*) from audit.reconciliation_results where batch_id=:id"
                    ),
                    {"id": batch},
                ).scalar_one()
                == 1
            )
            assert (
                conn.execute(
                    text("select error_code from audit.error_log where batch_id=:id"),
                    {"id": batch},
                ).scalar_one()
                == "RECON_SCAN_INCOMPLETE"
            )
    finally:
        source.dispose()
        ingestion._finish_batch(pg, batch, "SUCCEEDED")
