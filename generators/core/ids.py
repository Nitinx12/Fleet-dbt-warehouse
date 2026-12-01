"""ID generation that continues from MAX(id) and keeps the real source format."""

from __future__ import annotations

import re
from collections.abc import Iterable

_TRAILING_DIGITS = re.compile(r"^(?P<prefix>.*?)(?P<num>\d+)$")


def parse_id(value: str) -> tuple[str, int, int]:
    """Split an id into (prefix, number, zero-padded width)."""
    match = _TRAILING_DIGITS.match(value.strip())
    if match is None:
        raise ValueError(f"id {value!r} has no numeric suffix to increment")
    prefix = match.group("prefix")
    digits = match.group("num")
    return prefix, int(digits), len(digits)


def format_id(prefix: str, number: int, width: int) -> str:
    """Render prefix + zero-padded number to width."""
    if number < 0:
        raise ValueError(f"id number {number} is negative")
    return f"{prefix}{number:0{width}d}"


def next_id(max_id: str | None, *, prefix: str, width: int, start: int = 1) -> str:
    """Next id from a given max id, keeping format; None starts at `start`."""
    if max_id is None or not str(max_id).strip():
        return format_id(prefix, start, width)
    found_prefix, number, found_width = parse_id(str(max_id))
    # keep the real prefix/width of the source, not the caller's guess
    return format_id(found_prefix or prefix, number + 1, found_width)


def max_existing(existing: Iterable[str]) -> str | None:
    """Highest id among existing values (numeric suffix ordering)."""
    best: tuple[int, str] | None = None
    for value in existing:
        try:
            _, number, _ = parse_id(str(value))
        except ValueError:
            continue
        if best is None or number > best[0]:
            best = (number, str(value))
    return best[1] if best else None


def next_id_from(existing: Iterable[str], *, prefix: str, width: int) -> str:
    """Next id from an iterable of existing ids."""
    return next_id(max_existing(existing), prefix=prefix, width=width)
