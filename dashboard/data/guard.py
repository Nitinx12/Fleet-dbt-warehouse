"""Compare a read frame against its view contract; drift fails closed."""

from __future__ import annotations

from decimal import Decimal
from numbers import Number

import pandas as pd
from pandas.api.types import (
    is_bool_dtype,
    is_datetime64_any_dtype,
    is_integer_dtype,
    is_numeric_dtype,
    is_object_dtype,
    is_string_dtype,
)

from dashboard.data.registry import ViewSpec


def _family_ok(expected: str, column: pd.Series) -> bool:
    dtype = column.dtype
    if expected == "text":
        return is_object_dtype(dtype) or is_string_dtype(dtype)
    if expected in {"int", "bigint"}:
        return is_integer_dtype(dtype)
    if expected == "timestamp":
        return is_datetime64_any_dtype(dtype)
    if expected == "numeric":
        if is_numeric_dtype(dtype):
            return True
        if not is_object_dtype(dtype):
            return False
        values = [value for value in column if not pd.isna(value)]
        return all(
            isinstance(value, (Decimal, Number)) and not isinstance(value, bool)
            for value in values
        )
    if expected == "bool":
        return is_bool_dtype(dtype)
    return False


def drift(view: str, frame: pd.DataFrame, spec: ViewSpec) -> list[str]:
    """Return drift messages; an empty list means the frame matches the contract."""
    messages: list[str] = []
    for column in spec.columns:
        if column not in frame.columns:
            messages.append(f"{view}.{column}: missing")
    for column in frame.columns:
        if column not in spec.columns:
            messages.append(f"{view}.{column}: not in contract")
    for column, expected in spec.columns.items():
        if column in frame.columns and not _family_ok(expected, frame[column]):
            messages.append(f"{view}.{column}: {frame[column].dtype} is not {expected}")
    return messages
