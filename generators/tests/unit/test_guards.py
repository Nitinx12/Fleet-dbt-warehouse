"""Unit tests for config.guards exact messages."""

from __future__ import annotations

import pytest

from generators.config.guards import (
    DELETE_LIMIT_MSG,
    GuardError,
    check_delete_limit,
    mongo_hosts,
    require_host_allowed,
    require_write_enabled,
    require_write_targets_allowed,
)
from generators.config.settings import Settings, load_settings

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
    "GEN_ALLOWED_HOSTS": "localhost,127.0.0.1",
}


def _settings(**over: str) -> Settings:
    return load_settings({**BASE_ENV, **over})


def test_write_flag_required() -> None:
    with pytest.raises(
        GuardError, match="GEN_ALLOW_WRITE=1 is required before the generator writes"
    ):
        require_write_enabled(_settings(GEN_ALLOW_WRITE="0"))
    require_write_enabled(_settings(GEN_ALLOW_WRITE="1"))  # no raise


def test_host_not_allowed_message() -> None:
    s = _settings(GEN_ALLOW_WRITE="1")
    with pytest.raises(
        GuardError, match=r"mysql host 'evil\.example\.com' is not in GEN_ALLOWED_HOSTS"
    ):
        require_host_allowed(s, "mysql", "evil.example.com")


def test_write_targets_allowed_all_systems() -> None:
    require_write_targets_allowed(_settings(GEN_ALLOW_WRITE="1"))
    with pytest.raises(GuardError, match="mysql host"):
        require_write_targets_allowed(
            _settings(GEN_ALLOW_WRITE="1", MYSQL_HOST="db.prod.internal")
        )
    with pytest.raises(GuardError, match="mongo host"):
        require_write_targets_allowed(
            _settings(
                GEN_ALLOW_WRITE="1", MONGO_URI="mongodb://mongo.prod.internal:27017/db"
            )
        )
    with pytest.raises(GuardError, match="postgres host"):
        require_write_targets_allowed(
            _settings(GEN_ALLOW_WRITE="1", PG_HOST="pg.prod.internal")
        )


def test_write_flag_checked_before_hosts() -> None:
    # write flag off => refused regardless of hosts
    with pytest.raises(GuardError, match="GEN_ALLOW_WRITE=1 is required"):
        require_write_targets_allowed(_settings(GEN_ALLOW_WRITE="0", MYSQL_HOST="evil"))


def test_mongo_hosts_parsing() -> None:
    assert mongo_hosts("mongodb://user:pass@host:27017/db") == ["host"]
    assert mongo_hosts("mongodb://h1:27017,h2:27017/db") == ["h1", "h2"]
    assert mongo_hosts("mongodb://localhost/db") == ["localhost"]
    assert mongo_hosts("mongodb+srv://cluster.example.com/db") == [
        "cluster.example.com"
    ]
    assert mongo_hosts("mongodb://user:pass@[::1]:27017/db") == ["::1"]


def test_mongo_credentials_not_returned() -> None:
    hosts = mongo_hosts("mongodb://secretuser:secretpass@host:27017/db")
    assert hosts == ["host"]


def test_delete_limit() -> None:
    check_delete_limit("customers", 1, 100, 5)  # ok
    check_delete_limit("customers", 5, 100, 5)  # exactly at limit ok
    with pytest.raises(
        GuardError, match="deleting 6 of 100 rows exceeds GEN_MAX_DELETE_PCT=5"
    ):
        check_delete_limit("customers", 6, 100, 5)
    # message shape matches README
    try:
        check_delete_limit("customers", 6, 100, 5)
    except GuardError as e:
        assert DELETE_LIMIT_MSG.format(n=6, m=100, pct=5) in str(e)


def test_delete_limit_total_zero() -> None:
    check_delete_limit("customers", 0, 0, 5)  # no-op


def test_bulk_delete_bypasses_limit() -> None:
    check_delete_limit("customers", 50, 100, 5, allow_bulk_delete=True)
