"""Read-only SQLAlchemy engine built from Streamlit secrets."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine


def db_configured() -> bool:
    """True when a [postgres] secrets block is available."""
    try:
        return "postgres" in st.secrets
    except (FileNotFoundError, KeyError, TypeError):
        return False


@st.cache_resource
def get_engine() -> Engine:
    """Return the shared engine for the read-only dashboard role."""
    cfg = st.secrets["postgres"]
    url = URL.create(
        "postgresql+psycopg2",
        username=cfg["user"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg.get("port", 5432)),
        database=cfg["dbname"],
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 10, "sslmode": cfg.get("sslmode", "prefer")},
    )
