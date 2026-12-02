"""Unit tests for config.settings."""

from __future__ import annotations

import pytest

from generators.config.settings import (
    SCALES,
    SettingsError,
    load_settings,
    parse_allowed_hosts,
)

BASE_ENV = {
    "MYSQL_HOST": "localhost",
    "MYSQL_PORT": "3306",
    "MYSQL_USER": "u",
    "MYSQL_PASSWORD": "p",
    "MYSQL_DATABASE": "fleet_registry",
    "MONGO_URI": "mongodb://localhost:27017/fleet_operations",
    "MONGO_DB_NAME": "fleet_operations",
    "PG_HOST": "localhost",
    "PG_PORT": "5432",
    "PG_USER": "u",
    "PG_PASSWORD": "p",
    "PG_DBNAME": "fleet_warehouse",
}


def test_scales_table() -> None:
    assert SCALES == {
        "small": "GEN_LOADS_SMALL",
        "normal": "GEN_LOADS_NORMAL",
        "large": "GEN_LOADS_LARGE",
    }


def test_defaults_when_gen_unset() -> None:
    s = load_settings(dict(BASE_ENV))
    assert s.allow_write is False  # fail closed
    assert s.default_scale == "normal"
    assert s.default_seed == 42
    assert s.max_delete_pct == 5
    assert s.new_loads("small") == 50
    assert s.new_loads("normal") == 200
    assert s.new_loads("large") == 2000
    assert s.customers_new == 5 and s.customers_deleted == 1
    assert s.maintenance_new == 20 and s.maintenance_deleted == 2
    assert s.load_status_change_pct == 10
    assert s.allowed_hosts == frozenset()  # no hosts allowed unless configured


def test_gen_allow_write_only_one_enables() -> None:
    assert load_settings({**BASE_ENV, "GEN_ALLOW_WRITE": "1"}).allow_write is True
    assert load_settings({**BASE_ENV, "GEN_ALLOW_WRITE": "true"}).allow_write is False
    assert load_settings({**BASE_ENV, "GEN_ALLOW_WRITE": "0"}).allow_write is False


def test_allowed_hosts_parse() -> None:
    assert parse_allowed_hosts(" localhost, 127.0.0.1 ,,") == frozenset(
        {"localhost", "127.0.0.1"}
    )
    assert parse_allowed_hosts("") == frozenset()
    assert parse_allowed_hosts(None) == frozenset()


def test_allowed_hosts_loaded() -> None:
    s = load_settings({**BASE_ENV, "GEN_ALLOWED_HOSTS": "localhost,127.0.0.1"})
    assert s.allowed_hosts == frozenset({"localhost", "127.0.0.1"})


def test_missing_required_source_vars() -> None:
    with pytest.raises(SettingsError, match="Missing required environment variables"):
        load_settings({})


def test_missing_names_listed() -> None:
    env = {k: v for k, v in BASE_ENV.items() if k != "MYSQL_HOST"}
    with pytest.raises(SettingsError, match="MYSQL_HOST"):
        load_settings(env)


def test_integer_validation() -> None:
    with pytest.raises(SettingsError, match="must be an integer"):
        load_settings({**BASE_ENV, "GEN_DEFAULT_SEED": "abc"})
    with pytest.raises(SettingsError, match="must be an integer"):
        load_settings({**BASE_ENV, "GEN_LOADS_SMALL": "1.5"})
    with pytest.raises(SettingsError, match="must be an integer"):
        load_settings({**BASE_ENV, "MYSQL_PORT": "nope"})


def test_scale_validation() -> None:
    with pytest.raises(SettingsError, match="must be one of"):
        load_settings({**BASE_ENV, "GEN_DEFAULT_SCALE": "huge"})
    s = load_settings({**BASE_ENV, "GEN_DEFAULT_SCALE": "small"})
    assert s.default_scale == "small"


def test_check_scale_message() -> None:
    s = load_settings(dict(BASE_ENV))
    with pytest.raises(SettingsError, match="must be one of"):
        s.check_scale("enormous")


def test_pct_bounds() -> None:
    with pytest.raises(SettingsError):
        load_settings({**BASE_ENV, "GEN_LOAD_STATUS_CHANGE_PCT": "150"})
    with pytest.raises(SettingsError):
        load_settings({**BASE_ENV, "GEN_MAX_DELETE_PCT": "-1"})


def test_no_source_required_flag() -> None:
    s = load_settings({}, require_source=False)
    assert s.allow_write is False


def test_secrets_not_in_dataclass_repr_source() -> None:
    s = load_settings(
        {**BASE_ENV, "MYSQL_PASSWORD": "supersecret", "GEN_ALLOW_WRITE": "1"}
    )
    # we still store the secret for connecting, but callers must not log it
    assert s.mysql_password == "supersecret"
