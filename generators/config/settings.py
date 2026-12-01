"""Load GEN_* and source-connection settings from the environment; validate values."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]

# Scales map a name to the per-scale new-load volume knob.
SCALES: dict[str, str] = {
    "small": "GEN_LOADS_SMALL",
    "normal": "GEN_LOADS_NORMAL",
    "large": "GEN_LOADS_LARGE",
}

# Source connection settings this repo already uses.
REQUIRED_MYSQL = (
    "MYSQL_HOST",
    "MYSQL_PORT",
    "MYSQL_USER",
    "MYSQL_PASSWORD",
    "MYSQL_DATABASE",
)
REQUIRED_MONGO = ("MONGO_URI", "MONGO_DB_NAME")
REQUIRED_PG = ("PG_HOST", "PG_PORT", "PG_USER", "PG_PASSWORD", "PG_DBNAME")

# GEN_* integer knobs and their defaults (mirror .env.example).
_GEN_INT_DEFAULTS: dict[str, int] = {
    "GEN_MAX_DELETE_PCT": 5,
    "GEN_DEFAULT_SEED": 42,
    "GEN_LOADS_SMALL": 50,
    "GEN_LOADS_NORMAL": 200,
    "GEN_LOADS_LARGE": 2000,
    "GEN_CUSTOMERS_NEW": 5,
    "GEN_CUSTOMERS_UPDATED": 3,
    "GEN_CUSTOMERS_DELETED": 1,
    "GEN_MAINTENANCE_NEW": 20,
    "GEN_MAINTENANCE_UPDATED": 5,
    "GEN_MAINTENANCE_DELETED": 2,
    "GEN_LOAD_STATUS_CHANGE_PCT": 10,
}

GEN_ALLOW_WRITE = "GEN_ALLOW_WRITE"
GEN_ALLOWED_HOSTS = "GEN_ALLOWED_HOSTS"
GEN_MAX_DELETE_PCT = "GEN_MAX_DELETE_PCT"
GEN_DEFAULT_SCALE = "GEN_DEFAULT_SCALE"
GEN_DEFAULT_SEED = "GEN_DEFAULT_SEED"
GEN_LOAD_STATUS_CHANGE_PCT = "GEN_LOAD_STATUS_CHANGE_PCT"

# Every GEN_* variable documented in repo-root .env.example.
GEN_VARS: tuple[str, ...] = (
    GEN_ALLOW_WRITE,
    GEN_ALLOWED_HOSTS,
    GEN_MAX_DELETE_PCT,
    GEN_DEFAULT_SCALE,
    GEN_DEFAULT_SEED,
    "GEN_LOADS_SMALL",
    "GEN_LOADS_NORMAL",
    "GEN_LOADS_LARGE",
    "GEN_CUSTOMERS_NEW",
    "GEN_CUSTOMERS_UPDATED",
    "GEN_CUSTOMERS_DELETED",
    "GEN_MAINTENANCE_NEW",
    "GEN_MAINTENANCE_UPDATED",
    "GEN_MAINTENANCE_DELETED",
    GEN_LOAD_STATUS_CHANGE_PCT,
)


class SettingsError(ValueError):
    """Raised when environment values are missing or invalid."""


def _read_env_file() -> None:
    """Load repo-root .env without overriding already-set variables."""
    env_path = REPO_ROOT / ".env"
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path, override=False)


def _require(env: dict[str, str], names: tuple[str, ...]) -> None:
    """Raise listing every missing required variable name."""
    missing = [n for n in names if not (env.get(n) or "").strip()]
    if missing:
        raise SettingsError(
            f"Missing required environment variables: {', '.join(missing)}"
        )


def _int(env: dict[str, str], name: str, default: int | None = None) -> int:
    """Read an integer env var; clear error when not an integer."""
    raw = (env.get(name) or "").strip()
    if not raw:
        if default is not None:
            return default
        raise SettingsError(f"Missing required environment variables: {name}")
    try:
        return int(raw)
    except ValueError as exc:
        raise SettingsError(f"{name} must be an integer, got {raw!r}") from exc


def _non_negative_int(env: dict[str, str], name: str, default: int) -> int:
    """Read a non-negative integer env var."""
    value = _int(env, name, default)
    if value < 0:
        raise SettingsError(f"{name} must be an integer >= 0, got {value}")
    return value


def _pct(env: dict[str, str], name: str, default: int) -> int:
    """Read a 0-100 percentage integer."""
    value = _int(env, name, default)
    if not 0 <= value <= 100:
        raise SettingsError(f"{name} must be one of 0..100, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    """Resolved generator settings (no secrets are ever logged)."""

    # safety
    allow_write: bool
    allowed_hosts: frozenset[str]
    max_delete_pct: int
    # run defaults
    default_scale: str
    default_seed: int
    # per-scale volumes
    loads_per_scale: dict[str, int]
    customers_new: int
    customers_updated: int
    customers_deleted: int
    maintenance_new: int
    maintenance_updated: int
    maintenance_deleted: int
    load_status_change_pct: int
    # MySQL source
    mysql_host: str
    mysql_port: int
    mysql_user: str
    mysql_password: str
    mysql_database: str
    mysql_server_tz: str = "UTC"
    mysql_ssl_mode: str = ""
    # MongoDB source
    mongo_uri: str = ""
    mongo_db_name: str = ""
    # Postgres (verify read-only; host must be allow-listed)
    pg_host: str = ""
    pg_port: int = 5432
    pg_user: str = ""
    pg_password: str = ""
    pg_dbname: str = ""
    pg_sslmode: str = ""
    pg_channel_binding: str = ""
    # non-secret resolved hosts for manifest + guards
    mysql_display: dict[str, str] = field(default_factory=dict)

    def new_loads(self, scale: str) -> int:
        """New loads for a scale name."""
        key = SCALES[scale]
        return self.loads_per_scale[key]

    def check_scale(self, scale: str) -> str:
        """Validate a scale name; '... must be one of ...'."""
        if scale not in SCALES:
            allowed = ", ".join(sorted(SCALES))
            raise SettingsError(f"{scale!r} must be one of {allowed}")
        return scale


def parse_allowed_hosts(raw: str | None) -> frozenset[str]:
    """Parse comma-separated allowed hosts; empty means none allowed."""
    if not raw:
        return frozenset()
    return frozenset(h.strip().lower() for h in raw.split(",") if h.strip())


def load_settings(
    env: dict[str, str] | None = None, *, require_source: bool = True
) -> Settings:
    """Read and validate everything from the environment (and repo-root .env)."""
    if env is None:
        _read_env_file()
        env = {k: v for k, v in os.environ.items()}

    if require_source:
        _require(env, REQUIRED_MYSQL + REQUIRED_MONGO + REQUIRED_PG)

    def text(name: str, default: str = "") -> str:
        return (env.get(name) or default).strip()

    allow_write = text(GEN_ALLOW_WRITE, "0") == "1"
    allowed_hosts = parse_allowed_hosts(text(GEN_ALLOWED_HOSTS))
    max_delete_pct = _non_negative_int(
        env, GEN_MAX_DELETE_PCT, _GEN_INT_DEFAULTS[GEN_MAX_DELETE_PCT]
    )

    default_scale = text(GEN_DEFAULT_SCALE, "normal") or "normal"
    if default_scale not in SCALES:
        allowed = ", ".join(sorted(SCALES))
        raise SettingsError(
            f"GEN_DEFAULT_SCALE must be one of {allowed}, got {default_scale!r}"
        )
    default_seed = _int(env, GEN_DEFAULT_SEED, _GEN_INT_DEFAULTS[GEN_DEFAULT_SEED])

    loads_per_scale = {
        knob: _non_negative_int(env, knob, _GEN_INT_DEFAULTS[knob])
        for knob in SCALES.values()
    }

    mysql_port = _int(env, "MYSQL_PORT", 3306) if text("MYSQL_PORT") else 3306
    pg_port = _int(env, "PG_PORT", 5432) if text("PG_PORT") else 5432

    return Settings(
        allow_write=allow_write,
        allowed_hosts=allowed_hosts,
        max_delete_pct=max_delete_pct,
        default_scale=default_scale,
        default_seed=default_seed,
        loads_per_scale=loads_per_scale,
        customers_new=_non_negative_int(
            env, "GEN_CUSTOMERS_NEW", _GEN_INT_DEFAULTS["GEN_CUSTOMERS_NEW"]
        ),
        customers_updated=_non_negative_int(
            env, "GEN_CUSTOMERS_UPDATED", _GEN_INT_DEFAULTS["GEN_CUSTOMERS_UPDATED"]
        ),
        customers_deleted=_non_negative_int(
            env, "GEN_CUSTOMERS_DELETED", _GEN_INT_DEFAULTS["GEN_CUSTOMERS_DELETED"]
        ),
        maintenance_new=_non_negative_int(
            env, "GEN_MAINTENANCE_NEW", _GEN_INT_DEFAULTS["GEN_MAINTENANCE_NEW"]
        ),
        maintenance_updated=_non_negative_int(
            env, "GEN_MAINTENANCE_UPDATED", _GEN_INT_DEFAULTS["GEN_MAINTENANCE_UPDATED"]
        ),
        maintenance_deleted=_non_negative_int(
            env, "GEN_MAINTENANCE_DELETED", _GEN_INT_DEFAULTS["GEN_MAINTENANCE_DELETED"]
        ),
        load_status_change_pct=_pct(
            env,
            GEN_LOAD_STATUS_CHANGE_PCT,
            _GEN_INT_DEFAULTS[GEN_LOAD_STATUS_CHANGE_PCT],
        ),
        mysql_host=text("MYSQL_HOST"),
        mysql_port=mysql_port,
        mysql_user=text("MYSQL_USER"),
        mysql_password=env.get("MYSQL_PASSWORD") or "",
        mysql_database=text("MYSQL_DATABASE"),
        mysql_server_tz=text("MYSQL_SERVER_TZ", "UTC") or "UTC",
        mysql_ssl_mode=text("MYSQL_SSL_MODE"),
        mongo_uri=text("MONGO_URI"),
        mongo_db_name=text("MONGO_DB_NAME"),
        pg_host=text("PG_HOST"),
        pg_port=pg_port,
        pg_user=text("PG_USER"),
        pg_password=env.get("PG_PASSWORD") or "",
        pg_dbname=text("PG_DBNAME"),
        pg_sslmode=text("PG_SSLMODE"),
        pg_channel_binding=text("PG_CHANNEL_BINDING"),
    )
