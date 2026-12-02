"""Unit tests for core rng, names, fake values, changes (no database)."""

from __future__ import annotations

from decimal import Decimal

from generators.core.changes import Change, ChangeLog, delete, insert, update
from generators.core.fake_values import (
    FAKE_PREFIX,
    fake_fuel_card_number,
    fake_license_number,
    fake_vin,
)
from generators.core.names import STATES, city, first_name, last_name, state
from generators.core.rng import child_rng, rng


def test_same_seed_same_data() -> None:
    a, b = rng(42), rng(42)
    assert [a.random() for _ in range(5)] == [b.random() for _ in range(5)]


def test_different_seed_different_data() -> None:
    assert rng(1).random() != rng(2).random()


def test_child_rng_independent_streams() -> None:
    assert child_rng(7, "customers").random() != child_rng(7, "trucks").random()
    assert child_rng(7, "customers").random() == child_rng(7, "customers").random()


def test_names_are_fake_and_states_two_letter() -> None:
    r = rng(0)
    assert first_name(r)
    assert last_name(r).isalpha()
    assert state(r) in STATES
    assert city(r)
    assert len(state(r)) == 2 and state(r).isupper()


def test_fake_values_obviously_fake() -> None:
    r = rng(3)
    assert fake_fuel_card_number(r).startswith(FAKE_PREFIX)
    assert fake_license_number(r).startswith(FAKE_PREFIX)
    assert fake_vin(r).startswith(FAKE_PREFIX)
    assert len(fake_vin(r)) == 17


def test_change_records() -> None:
    c = insert("customers", {"customer_id": "CUST00211"}, {"customer_id": "CUST00211"})
    assert (
        c.op == "insert"
        and c.before is None
        and c.after == {"customer_id": "CUST00211"}
    )
    u = update("customers", {"customer_id": "CUST00001"}, {"x": 1}, {"x": 2})
    assert u.op == "update" and u.before == {"x": 1} and u.after == {"x": 2}
    d = delete("customers", {"customer_id": "CUST00001"}, {"x": 1})
    assert d.op == "delete" and d.after is None


def test_change_to_dict_stringifies_decimal() -> None:
    c = Change(op="insert", table="t", key={"k": 1}, after={"money": Decimal("1.23")})
    d = c.to_dict()
    assert d["after"]["money"] == "1.23"


def test_change_log() -> None:
    log = ChangeLog()
    log.add(insert("t", {"k": 1}, {"k": 1}))
    log.extend([delete("t", {"k": 1}, {"k": 1})])
    assert len(log.changes) == 2
