"""Deterministic result-shape chart selection and safe rendering prep."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from numbers import Number

import pandas as pd
import plotly.graph_objects as go
from pandas.api.types import (
    is_bool_dtype,
    is_datetime64_any_dtype,
    is_numeric_dtype,
)

from dashboard import config
from dashboard.helpers.format import format_ist


class ChartKind(StrEnum):
    TABLE = "table"
    BAR = "bar"
    LINE = "line"


@dataclass(frozen=True)
class ChartPlan:
    kind: ChartKind
    x: str | None = None
    y: str | None = None


def _numeric_columns(frame: pd.DataFrame) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        name = str(column)
        series = frame[column]
        if isinstance(series, pd.DataFrame) or is_bool_dtype(series.dtype):
            continue
        if is_numeric_dtype(series.dtype):
            columns.append(name)
            continue
        non_null = [value for value in series if not _isna(value)]
        if non_null and all(
            isinstance(value, Number | Decimal) and not isinstance(value, bool)
            for value in non_null
        ):
            columns.append(name)
    return columns


def _isna(value: object) -> bool:
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _time_columns(frame: pd.DataFrame) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        name = str(column)
        series = frame[column]
        if isinstance(series, pd.DataFrame):
            continue
        if is_datetime64_any_dtype(series.dtype):
            columns.append(name)
            continue
        non_null = [value for value in series if not _isna(value)]
        if non_null and all(
            isinstance(value, datetime | pd.Timestamp) for value in non_null
        ):
            columns.append(name)
    return columns


def _category_columns(
    frame: pd.DataFrame, numeric: set[str], time: set[str]
) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        name = str(column)
        if name in numeric or name in time:
            continue
        series = frame[column]
        if isinstance(series, pd.DataFrame):
            continue
        if any(not _isna(value) for value in series):
            columns.append(name)
    return columns


def choose_chart(frame: pd.DataFrame) -> ChartPlan:
    """Choose bar, line or table solely from result shape."""
    if frame.empty:
        return ChartPlan(ChartKind.TABLE)

    numeric = _numeric_columns(frame)
    if not numeric:
        return ChartPlan(ChartKind.TABLE)

    time_columns = _time_columns(frame)
    if time_columns:
        return ChartPlan(ChartKind.LINE, x=time_columns[0], y=numeric[0])

    category_columns = _category_columns(frame, set(numeric), set(time_columns))
    if category_columns:
        return ChartPlan(ChartKind.BAR, x=category_columns[0], y=numeric[0])

    return ChartPlan(ChartKind.TABLE)


def _to_ist(series: pd.Series) -> pd.Series:
    parsed = pd.to_datetime(series, utc=True, errors="coerce")
    return parsed.dt.tz_convert(config.DISPLAY_TZ)


def make_figure(frame: pd.DataFrame, plan: ChartPlan) -> go.Figure | None:
    """Build a fleet-template bar or line chart for a fitting result."""
    if plan.kind is ChartKind.TABLE or plan.x is None or plan.y is None:
        return None
    if plan.x not in frame.columns or plan.y not in frame.columns:
        return None

    x_name = plan.x
    y_name = plan.y
    work = frame[[x_name, y_name]].copy()
    work = work.dropna(subset=[x_name, y_name])
    if work.empty:
        return None

    numeric = pd.to_numeric(work[y_name], errors="coerce")
    work[y_name] = numeric
    work = work.dropna(subset=[y_name])
    if work.empty:
        return None

    if plan.kind is ChartKind.LINE:
        fig = go.Figure(
            go.Scatter(
                x=_to_ist(work[x_name]),
                y=work[y_name],
                mode="lines+markers",
                line={"width": 2},
                marker={"size": 6},
                name=y_name,
            )
        )
    elif plan.kind is ChartKind.BAR:
        categories = work[x_name]
        if is_datetime64_any_dtype(categories.dtype):
            categories = _to_ist(categories)
        fig = go.Figure(
            go.Bar(
                x=categories.astype(str),
                y=work[y_name],
                name=y_name,
                marker={"cornerradius": 3},
            )
        )
    else:
        return None

    fig.update_layout(
        title="",
        height=320,
        margin={"l": 24, "r": 24, "t": 24, "b": 24},
        xaxis_title=x_name,
        yaxis_title=y_name,
    )
    return fig


def _format_top(value: object) -> str:
    if _isna(value):
        return "no value"
    if isinstance(value, datetime | pd.Timestamp):
        return format_ist(value)
    text = str(value)
    if len(text) > 120:
        return f"{text[:117]}..."
    return text


def _row_count(row_count: int) -> str:
    return f"{row_count} {'row' if row_count == 1 else 'rows'}"


def build_caption(frame: pd.DataFrame) -> str:
    """Deterministic one-line row-count and top-value caption."""
    row_count = len(frame)
    if row_count == 0:
        return "0 rows. No values returned."
    if not len(frame.columns):
        return f"{_row_count(row_count)}. No columns returned."

    numeric = _numeric_columns(frame)
    if numeric:
        column = numeric[0]
        values = pd.to_numeric(frame[column], errors="coerce").dropna()
        if not values.empty:
            top_index = values.idxmax()
            top_value = frame.loc[top_index, column]
            return f"{_row_count(row_count)}. Top value: {column} = {_format_top(top_value)}."

    column = str(frame.columns[0])
    for value in frame.iloc[:, 0]:
        if not _isna(value):
            return (
                f"{_row_count(row_count)}. Top value: {column} = {_format_top(value)}."
            )
    return f"{_row_count(row_count)}. No non-null values."


def display_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Render-ready frame with timestamps displayed in IST."""
    out = frame.copy()
    for index, column in enumerate(out.columns):
        series = out.iloc[:, index]
        if is_datetime64_any_dtype(series.dtype):
            converted = _to_ist(series).map(
                lambda value: format_ist(value) if not _isna(value) else ""
            )
            out.isetitem(index, converted.fillna(""))
        else:
            out.isetitem(index, series.map(_table_value))
    return out


def _table_value(value: object) -> object:
    if value is None or _isna(value):
        return None
    if isinstance(value, str | int | float | bool | Decimal):
        return value
    if isinstance(value, datetime | pd.Timestamp):
        return format_ist(value)
    return str(value)
