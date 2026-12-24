"""Check the value and key semantics of reconciliation digests."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

from scripts.bronze_reconciliation import compare, inventory


def test_digest_is_independent_of_scan_order_and_numeric_scale() -> None:
    """Equivalent decimals and UTC instants match across database adapters."""
    columns = ("id", "amount", "time", "raw")
    now = datetime(2020, 1, 1, tzinfo=UTC)
    row = {"id": "a", "amount": Decimal("1.2000"), "time": now, "raw": None}
    other = dict(row, id="b", raw="")
    equivalent = dict(
        row, amount=Decimal("1.2"), time=now.astimezone(timezone(timedelta(hours=5)))
    )
    source = inventory([row, other], columns, ("id",))
    bronze = inventory([other, equivalent], columns, ("id",))
    assert compare(source, bronze)["status"] == "MATCH"
    assert source.checksum == bronze.checksum
    for changed in (dict(row, raw=""), dict(row, raw="null")):
        assert (
            compare(source, inventory([changed, other], columns, ("id",)))["status"]
            == "MISMATCH"
        )


def test_duplicate_keys_are_reported_even_with_equal_checksums() -> None:
    """Duplicates cannot certify that a business key represents a single row."""
    rows = [{"part": "a", "id": "b"}] * 2
    scanned = inventory(rows, ("part", "id"), ("part", "id"))
    result = compare(scanned, scanned)
    assert result["status"] == "MISMATCH"
    assert "duplicate_rows=2" in result["message"]
