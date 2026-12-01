"""Obviously-fake sensitive values; never real PII."""

from __future__ import annotations

import random

FAKE_PREFIX = "FAKE"


def fake_fuel_card_number(rng: random.Random) -> str:
    """Obviously fake fuel card; silver masks to last four; never synced."""
    return f"{FAKE_PREFIX}CARD{rng.randint(0, 99999999):08d}"


def fake_license_number(rng: random.Random, state: str = "XX") -> str:
    """Obviously fake driver license; raw stops at staging; hashed downstream."""
    return f"{FAKE_PREFIX}-DL-{state}-{rng.randint(0, 999999):06d}"


def fake_vin(rng: random.Random) -> str:
    """Obviously fake 17-char VIN."""
    return f"{FAKE_PREFIX}VIN{rng.randint(0, 99999999999):011d}"[:17].ljust(17, "0")


def fake_account(n: int) -> str:
    """Obviously fake account reference."""
    return f"{FAKE_PREFIX}-ACCT-{n:08d}"
