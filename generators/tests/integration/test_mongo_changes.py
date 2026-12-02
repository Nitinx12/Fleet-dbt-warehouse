"""Integration: Mongo source insert/update/delete on a throwaway DB.

Skipped unless GEN_RUN_INTEGRATION=1 and reachable MongoDB; uses a scratch
database (fleet_it_gen_*), never shared dev data; drops it afterwards.
"""

from __future__ import annotations

import os
import uuid

import pytest

pymongo = pytest.importorskip("pymongo")

from generators.sources.mongo import maintenance_records

RUN = os.environ.get("GEN_RUN_INTEGRATION") == "1"

DOC = {
    "maintenance_id": "MAINT99999999",
    "truck_id": "TRK00001",
    "maintenance_date": "2024-01-01",
    "maintenance_type": "Inspection",
    "odometer_reading": "1000",
    "labor_hours": "2.0",
    "labor_cost": "100.00",
    "parts_cost": "50.00",
    "total_cost": "150.00",
    "facility_location": "Sample Shop",
    "downtime_hours": "3.0",
    "service_description": "synthetic test record",
    "loaded_at": "1970-01-01T00:00:00Z",
}


@pytest.mark.integration
def test_mongo_maintenance_insert_update_delete_throwaway() -> None:
    if not RUN:
        pytest.skip(
            "set GEN_RUN_INTEGRATION=1 with reachable MongoDB for throwaway-DB test"
        )
    uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    scratch = f"fleet_it_gen_{uuid.uuid4().hex[:8]}"
    try:
        client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=3000)
        client.admin.command("ping")
    except pymongo.errors.PyMongoError as exc:
        pytest.skip(f"no throwaway MongoDB available: {type(exc).__name__}")

    db = client[scratch]
    try:
        ins = maintenance_records.insert(db, DOC)
        assert ins.op == "insert"
        assert maintenance_records.count(db) == 1
        # values are strings
        stored = db["maintenance_records"].find_one({"maintenance_id": "MAINT99999999"})
        assert isinstance(stored["odometer_reading"], str)

        upd = maintenance_records.update(db, "MAINT99999999", {"downtime_hours": "4.5"})
        assert upd.op == "update" and upd.after["downtime_hours"] == "4.5"

        deleted = maintenance_records.delete(db, "MAINT99999999")
        assert deleted.op == "delete"
        assert maintenance_records.count(db) == 0
    finally:
        client.drop_database(scratch)
        client.close()
