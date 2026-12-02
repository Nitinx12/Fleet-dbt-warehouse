"""Obviously-fake name pools (no real PII)."""

from __future__ import annotations

import random

FIRST_NAMES: tuple[str, ...] = (
    "Alex",
    "Sam",
    "Jordan",
    "Taylor",
    "Casey",
    "Riley",
    "Morgan",
    "Jamie",
    "Quinn",
    "Avery",
    "Reese",
    "Skyler",
    "Drew",
    "Cameron",
    "Pat",
    "Robin",
)
LAST_NAMES: tuple[str, ...] = (
    "Testperson",
    "Example",
    "Sample",
    "Fakerson",
    "Placeholder",
    "Demo",
    "Notreal",
    "Synthetic",
    "Generated",
    "Mockwell",
    "Testworth",
    "Dummy",
)
# Fake company / terminal names; clearly synthetic.
COMPANY_WORDS: tuple[str, ...] = (
    "Sample",
    "Example",
    "Test",
    "Demo",
    "Synthetic",
    "Placeholder",
)
CITIES: tuple[str, ...] = (
    "Atlanta",
    "Chicago",
    "Dallas",
    "Denver",
    "Houston",
    "Miami",
    "New York",
    "Phoenix",
    "Seattle",
    "Columbus",
    "Nashville",
    "Memphis",
)
STATES: tuple[str, ...] = (
    "AL",
    "AZ",
    "CA",
    "CO",
    "FL",
    "GA",
    "IL",
    "IN",
    "MI",
    "MN",
    "MO",
    "NC",
    "NV",
    "NY",
    "OH",
    "OK",
    "OR",
    "PA",
    "TN",
    "TX",
    "UT",
    "WA",
    "WI",
)
TRUCK_MAKES: tuple[str, ...] = (
    "Ford",
    "Freightliner",
    "Peterbilt",
    "Volvo",
    "Kenworth",
)


def first_name(rng: random.Random) -> str:
    """A fake first name."""
    return rng.choice(FIRST_NAMES)


def last_name(rng: random.Random) -> str:
    """A fake last name (never a real surname)."""
    return rng.choice(LAST_NAMES)


def city(rng: random.Random) -> str:
    """A US-style city name."""
    return rng.choice(CITIES)


def state(rng: random.Random) -> str:
    """A two-letter US state code."""
    return rng.choice(STATES)


def company_name(rng: random.Random) -> str:
    """An obviously synthetic company name."""
    return f"{rng.choice(COMPANY_WORDS)} {rng.choice(('Logistics', 'Freight', 'Transport', 'Haulage'))}"


def truck_make(rng: random.Random) -> str:
    """A truck make."""
    return rng.choice(TRUCK_MAKES)
