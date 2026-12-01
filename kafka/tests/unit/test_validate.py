"""Unit tests for the Spark-side contract validator and dead-letter routing."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fleet_stream.contract import load_contract, validate_event
from fleet_stream.job.validate import (
    dlq_value,
    payload_schema,
    validation_reasons,
)
from fleet_stream.producer.faults import FaultInjector
from fleet_stream.settings import from_env

pytestmark = pytest.mark.unit


def _event() -> dict[str, object]:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return {
        "event_id": "evt-1",
        "load_id": "load-1",
        "trip_id": "trip-1",
        "stop_type": "PICKUP",
        "facility_id": "FAC-1",
        "scheduled_datetime": now.isoformat(),
        "actual_datetime": (now + timedelta(minutes=5)).isoformat(),
        "detention_minutes": 0,
        "on_time_flag": False,
        "location_city": "Pune",
        "location_state": "MH",
        "loaded_at": now.isoformat(),
        "event_type": "ARRIVED",
        "event_time": (now + timedelta(minutes=5)).isoformat(),
    }


def _settings(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> Any:
    defaults = {"ENV": "dev", "KAFKA_TOPIC_PREFIX": "dev.", "STREAM_SOURCE": "fixture"}
    for key, value in (defaults | overrides).items():
        monkeypatch.setenv(key, value)
    return from_env()


def test_missing_payload_is_rejected_without_raising() -> None:
    """A null Kafka value is a rejection, not an exception."""
    contract = load_contract()

    assert validation_reasons(None, contract) == ["missing payload"]


def test_malformed_json_is_rejected_without_raising() -> None:
    """Truncated JSON must route to the DLQ instead of crashing the batch."""
    contract = load_contract()

    assert validation_reasons('{"event_id":', contract) == ["invalid json"]
    assert validation_reasons("not json at all", contract) == ["invalid json"]


@pytest.mark.parametrize("value", ['["evt-1"]', '"evt-1"', "42", "null", "true"])
def test_non_object_payloads_are_rejected(value: str) -> None:
    """Valid JSON that is not an object is still a contract violation."""
    contract = load_contract()

    assert validation_reasons(value, contract) == ["payload is not an object"]


def test_missing_required_field_is_reported() -> None:
    """Dropping a contract column yields one named reason."""
    contract = load_contract()
    payload = _event()
    del payload["event_id"]

    reasons = validation_reasons(json.dumps(payload), contract)

    assert "missing field: event_id" in reasons


def test_wrong_type_is_reported_with_the_expected_type() -> None:
    """A stringified integer is rejected against the staged type."""
    contract = load_contract()
    payload = _event()
    payload["detention_minutes"] = "7"

    reasons = validation_reasons(json.dumps(payload), contract)

    assert "wrong type: detention_minutes expected int" in reasons


def test_unknown_field_is_reported() -> None:
    """An undeclared column can never reach the realtime schema."""
    contract = load_contract()
    payload = _event()
    payload["license_number"] = "MH-01-12345678901"

    reasons = validation_reasons(json.dumps(payload), contract)

    assert "unknown field: license_number" in reasons


def test_contract_event_passes_with_no_reasons() -> None:
    """The happy path returns an empty reason list, matching validate_event."""
    contract = load_contract()
    payload = _event()

    assert validation_reasons(json.dumps(payload), contract) == []
    assert validate_event(payload, contract).ok


def test_dlq_value_records_origin_and_joined_reasons() -> None:
    """Every rejection keeps the original bytes and where it came from."""
    original = '{"event_id":'
    body = json.loads(
        dlq_value(original, ["invalid json", "missing payload"], "dev.events", 3, 17)
    )

    assert body["reason"] == "invalid json; missing payload"
    assert body["original"] == original
    assert (body["topic"], body["partition"], body["offset"]) == ("dev.events", 3, 17)
    assert list(body) == sorted(body)


def test_dlq_value_marks_an_unexplained_rejection() -> None:
    """An empty reason list still produces a usable DLQ record."""
    body = json.loads(dlq_value(None, [], "dev.events", 0, 0))

    assert body["reason"] == "rejected"
    assert body["original"] is None


def test_payload_schema_matches_the_contract_columns() -> None:
    """The Spark schema carries every contract column in declaration order."""
    pytest.importorskip("pyspark")
    contract = load_contract()

    schema = payload_schema(contract)

    assert [field.name for field in schema.fields] == [
        column.name for column in contract.columns
    ]


def test_fault_injector_is_deterministic_for_a_fixed_seed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same seed replays the same duplicates and late arrivals."""
    contract = load_contract()
    settings = _settings(
        monkeypatch,
        STREAM_SEED="42",
        STREAM_DUPLICATE_FRACTION="0.5",
        STREAM_LATE_FRACTION="0.5",
    )
    events = [{**_event(), "event_id": f"evt-{index}"} for index in range(20)]

    def plan() -> list[Any]:
        injector = FaultInjector(settings, contract.allowed_lateness_minutes)
        return injector.plan(events)

    first = plan()
    second = plan()

    assert [(item.event, item.duplicate, item.late) for item in first] == [
        (item.event, item.duplicate, item.late) for item in second
    ]
    assert len(first) >= len(events)
