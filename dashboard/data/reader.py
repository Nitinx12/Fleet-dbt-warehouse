"""Read allowlisted views; every failure returns an empty frame and a safe message."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from dashboard import config
from dashboard.data import engine, guard, registry
from dashboard.helpers.clock import now

log = logging.getLogger(__name__)

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
_SAFE_ERRORS = {
    "unknown": "is not on the dashboard allowlist",
    "contract": "does not match its contract",
    "config": "could not be read; add [postgres] secrets or set DASHBOARD_DEMO=1",
    "demo": "has no fixture snapshot for demo mode",
}


@dataclass(frozen=True)
class ReadResult:
    """A frame plus an optional safe-to-display error message."""

    frame: pd.DataFrame
    error: str | None = None
    read_at: datetime | None = None
    reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _fixture(spec: registry.ViewSpec) -> pd.DataFrame:
    path = _FIXTURES / f"{spec.name.replace('.', '__')}.csv"
    if not path.exists():
        raise FileNotFoundError(spec.name)
    frame = pd.read_csv(path)
    frame.columns = [str(c).strip() for c in frame.columns]
    return frame


def _query(spec: registry.ViewSpec) -> pd.DataFrame:
    schema, name = spec.name.split(".")
    with engine.get_engine().connect() as conn:
        columns = [
            row[0]
            for row in conn.execute(
                text(
                    "select column_name from information_schema.columns "
                    "where table_schema=:schema and table_name=:table "
                    "order by ordinal_position"
                ),
                {"schema": schema, "table": name},
            )
        ]
        order = next(
            (
                column
                for column in reversed(columns)
                if column.endswith(("_at", "_date"))
            ),
            None,
        )
        sql = f"select * from {schema}.{name}"  # name comes from the allowlist only
        if order:
            sql += f' order by "{order.replace(chr(34), chr(34) * 2)}" desc nulls last'
        return pd.read_sql(text(sql + " limit 100"), conn)


def _coerce(frame: pd.DataFrame, spec: registry.ViewSpec) -> pd.DataFrame:
    """Cast fixture strings to their contract types; live reads already match."""
    frame = frame.copy()
    for column, expected in spec.columns.items():
        if column not in frame:
            continue
        if expected == "timestamp" and not pd.api.types.is_datetime64_any_dtype(
            frame[column]
        ):
            frame[column] = pd.to_datetime(frame[column], utc=True, errors="coerce")
        elif expected in {"int", "bigint"} and not pd.api.types.is_integer_dtype(
            frame[column]
        ):
            frame[column] = pd.to_numeric(frame[column], errors="coerce").astype(
                "Int64"
            )
        elif expected == "numeric" and not pd.api.types.is_numeric_dtype(frame[column]):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        elif expected == "bool" and not pd.api.types.is_bool_dtype(frame[column]):
            frame[column] = frame[column].astype("boolean")
        elif expected == "text" and not pd.api.types.is_string_dtype(frame[column]):
            frame[column] = frame[column].astype("string")
    return frame


def _read_impl(view: str) -> ReadResult:
    try:
        spec = registry.spec_for(view)
    except registry.UnknownViewError:
        return ReadResult(
            pd.DataFrame(), f"{view} {_SAFE_ERRORS['unknown']}", reason="UNKNOWN_VIEW"
        )
    except registry.ContractError as exc:
        log.warning("contract load failed: %s", exc)
        return ReadResult(
            pd.DataFrame(), "view contracts are invalid", reason="INVALID_CONTRACT"
        )

    try:
        if config.demo_enabled():
            raw = _fixture(spec)
        elif not engine.db_configured():
            return ReadResult(
                pd.DataFrame(),
                f"{view} {_SAFE_ERRORS['config']}",
                reason="CONFIG_MISSING",
            )
        else:
            raw = _query(spec)
    except FileNotFoundError:
        return ReadResult(
            pd.DataFrame(), f"{view} {_SAFE_ERRORS['demo']}", reason="FIXTURE_MISSING"
        )
    except (SQLAlchemyError, OSError, ValueError) as exc:
        log.warning("read %s failed: %s", view, type(exc).__name__)
        return ReadResult(
            pd.DataFrame(),
            f"{view} could not be read ({type(exc).__name__})",
            reason="READ_FAILED",
        )

    try:
        frame = _coerce(raw, spec)
    except (ValueError, TypeError) as exc:
        log.warning("coerce %s failed: %s", view, type(exc).__name__)
        return ReadResult(
            pd.DataFrame(),
            f"{view} could not be read ({type(exc).__name__})",
            reason="TYPE_DRIFT",
        )

    problems = guard.drift(view, frame, spec)
    if problems:
        detail = "; ".join(problems[:3])
        return ReadResult(
            pd.DataFrame(),
            f"{view} {_SAFE_ERRORS['contract']}: {detail}",
            reason="CONTRACT_DRIFT",
        )
    frame.attrs["time_column"] = spec.time_column
    frame.attrs["status_column"] = spec.status_column
    return ReadResult(frame, read_at=now())


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def _read_cached_60(view: str) -> ReadResult:
    return _read_impl(view)


@st.cache_data(ttl=config.REALTIME_CACHE_SECONDS, show_spinner=False)
def _read_cached_10(view: str) -> ReadResult:
    return _read_impl(view)


def read_view(view: str) -> ReadResult:
    """Return a contract-checked frame for ``view``; failures fail closed."""
    try:
        spec = registry.spec_for(view)
    except registry.UnknownViewError:
        return ReadResult(
            pd.DataFrame(), f"{view} {_SAFE_ERRORS['unknown']}", reason="UNKNOWN_VIEW"
        )
    except registry.ContractError as exc:
        log.warning("contract load failed: %s", exc)
        return ReadResult(
            pd.DataFrame(), "view contracts are invalid", reason="INVALID_CONTRACT"
        )
    if spec.ttl_seconds <= config.REALTIME_CACHE_SECONDS:
        return _read_cached_10(view)
    return _read_cached_60(view)
