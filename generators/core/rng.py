"""Seeded randomness: standard-library random.Random; same seed gives same data."""

from __future__ import annotations

import random


def rng(seed: int) -> random.Random:
    """Return a fresh Random seeded deterministically."""
    return random.Random(seed)


def child_rng(seed: int, stream: str) -> random.Random:
    """Independent deterministic stream derived from a base seed + name."""
    return random.Random(f"{seed}:{stream}")
