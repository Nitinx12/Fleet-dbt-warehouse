"""Unit tests for generators.core.ids."""

from __future__ import annotations

import pytest

from generators.core.ids import (
    format_id,
    max_existing,
    next_id,
    next_id_from,
    parse_id,
)


def test_parse_id_splits_prefix_number_width() -> None:
    assert parse_id("CUST00210") == ("CUST", 210, 5)
    assert parse_id("LOAD00000001") == ("LOAD", 1, 8)
    assert parse_id("EVT00170820") == ("EVT", 170820, 8)


def test_parse_id_rejects_no_numeric_suffix() -> None:
    with pytest.raises(ValueError, match="numeric suffix"):
        parse_id("CUST")


def test_format_id_zero_pads() -> None:
    assert format_id("CUST", 211, 5) == "CUST00211"
    assert format_id("LOAD", 85411, 8) == "LOAD00085411"


def test_format_id_rejects_negative() -> None:
    with pytest.raises(ValueError):
        format_id("X", -1, 3)


def test_next_id_continues_from_max_keeping_format() -> None:
    assert next_id("CUST00210", prefix="CUST", width=5) == "CUST00211"
    assert next_id("LOAD00085410", prefix="LOAD", width=8) == "LOAD00085411"
    assert next_id("MAINT00002920", prefix="MAINT", width=8) == "MAINT00002921"


def test_next_id_none_starts_at_start() -> None:
    assert next_id(None, prefix="CUST", width=5) == "CUST00001"
    assert next_id("", prefix="CUST", width=5) == "CUST00001"


def test_next_id_keeps_real_prefix_and_width() -> None:
    assert next_id("ZZZ9", prefix="CUST", width=5) == "ZZZ10"


def test_max_existing_orders_by_number() -> None:
    assert max_existing(["CUST00009", "CUST00010", "CUST00002"]) == "CUST00010"
    assert max_existing([]) is None
    assert max_existing(["nope"]) is None


def test_next_id_from_existing() -> None:
    assert next_id_from(["TRK00001", "TRK00003"], prefix="TRK", width=5) == "TRK00004"
