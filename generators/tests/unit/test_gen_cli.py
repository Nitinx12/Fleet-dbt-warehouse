"""Unit tests for gen CLI parsing + guard evaluation + dry-run ordering (no writes)."""

from __future__ import annotations

from generators import gen
from generators.config.settings import load_settings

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


def _settings(**over: str):
    return load_settings({**BASE_ENV, **over})


def test_arguments_defaults() -> None:
    args = gen._arguments([])
    assert args.scenario is None and args.seed is None and args.scale is None
    assert args.dry_run is False and args.allow_bulk_delete is False


def test_arguments_flags() -> None:
    args = gen._arguments(
        [
            "--scenario",
            "bulk_delete",
            "--seed",
            "7",
            "--scale",
            "small",
            "--allow-bulk-delete",
            "--dry-run",
        ]
    )
    assert args.scenario == "bulk_delete" and args.seed == 7 and args.scale == "small"
    assert args.allow_bulk_delete is True and args.dry_run is True


def test_scenarios() -> None:
    assert gen.SCENARIOS == ("daily", "late_arriving", "bad_data", "bulk_delete")


def test_evaluate_guards_write_flag() -> None:
    off = gen.evaluate_guards(_settings(GEN_ALLOW_WRITE="0"))
    assert any(not r["passed"] and "GEN_ALLOW_WRITE" in r["check"] for r in off)
    on = gen.evaluate_guards(_settings(GEN_ALLOW_WRITE="1"))
    assert all(r["passed"] for r in on)


def test_evaluate_guards_host_not_allowed() -> None:
    results = gen.evaluate_guards(
        _settings(GEN_ALLOW_WRITE="1", MYSQL_HOST="evil.example.com")
    )
    assert any(not r["passed"] and "mysql" in r["check"] for r in results)


def test_source_hosts_no_credentials() -> None:
    hosts = gen._source_hosts(
        _settings(GEN_ALLOW_WRITE="1", MYSQL_PASSWORD="topsecret")
    )
    blob = str(hosts)
    assert "topsecret" not in blob and "password" not in blob.lower()
