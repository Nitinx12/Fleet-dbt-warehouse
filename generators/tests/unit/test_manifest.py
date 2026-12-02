"""Manifest model + writer unit tests (no database)."""

from __future__ import annotations

import json

from generators.manifest.models import Manifest, RunMetadata, TableKeys
from generators.manifest.writer import (
    latest_manifest,
    write_manifest,
    write_manifest_on_failure,
)


def _manifest() -> Manifest:
    return Manifest(
        run=RunMetadata(
            run_id="r1",
            scenario="daily",
            seed=42,
            scale="small",
            started_at="2026-01-01T00:00:00+00:00",
            source_hosts={"mysql": {"host": "localhost"}},
            watermarks_before={"loads": "2024-12-31"},
            max_id_before={"loads": "LOAD00085410"},
        )
    )


def test_table_keys_add_and_counts() -> None:
    t = TableKeys(table="customers")
    t.add("insert", {"customer_id": "CUST00211"})
    t.add("update", {"customer_id": "CUST00001"})
    t.add("delete", {"customer_id": "CUST00210"})
    d = t.to_dict()
    assert d["counts"] == {"inserted": 1, "updated": 1, "deleted": 1}
    assert d["inserted_keys"] == [{"customer_id": "CUST00211"}]


def test_manifest_add_change_and_totals() -> None:
    m = _manifest()
    m.add_change(
        {
            "op": "insert",
            "table": "customers",
            "key": {"customer_id": "CUST00211"},
            "before": None,
            "after": {},
        }
    )
    m.add_change(
        {
            "op": "delete",
            "table": "customers",
            "key": {"customer_id": "CUST00210"},
            "before": {},
            "after": None,
        }
    )
    assert m.totals() == {"inserted": 1, "updated": 0, "deleted": 1}
    assert m.tables["customers"].inserted_keys == [{"customer_id": "CUST00211"}]


def test_writer_writes_json(tmp_path) -> None:
    m = _manifest()
    m.add_change(
        {
            "op": "insert",
            "table": "loads",
            "key": {"load_id": "LOAD00085411"},
            "before": None,
            "after": {},
        }
    )
    path = write_manifest(m, manifest_dir=tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["run"]["scenario"] == "daily" and data["run"]["seed"] == 42
    assert data["tables"]["loads"]["inserted_keys"] == [{"load_id": "LOAD00085411"}]
    assert data["run"]["finished_at"] is not None
    assert data["run"]["source_hosts"]["mysql"]["host"] == "localhost"
    # no credentials
    assert "password" not in json.dumps(data).lower()


def test_writer_writes_on_partial_failure(tmp_path) -> None:
    m = _manifest()
    m.add_change(
        {
            "op": "insert",
            "table": "loads",
            "key": {"load_id": "LOAD00085411"},
            "before": None,
            "after": {},
        }
    )
    m.run.error = "boom"
    path = write_manifest_on_failure(m, manifest_dir=tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["run"]["failed"] is True
    assert data["totals"]["inserted"] == 1  # applied-so-far recorded


def test_latest_manifest(tmp_path) -> None:
    assert latest_manifest(tmp_path) is None
    m = _manifest()
    m.run.run_id = "a"
    write_manifest(m, manifest_dir=tmp_path)
    m2 = _manifest()
    m2.run.run_id = "b"
    write_manifest(m2, manifest_dir=tmp_path)
    assert latest_manifest(tmp_path).name == "b.json"


def test_no_secrets_in_manifest(tmp_path) -> None:
    m = _manifest()
    m.run.source_hosts = {"mysql": {"host": "localhost", "database": "fleet_registry"}}
    path = write_manifest(m, manifest_dir=tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "password" not in text.lower()
