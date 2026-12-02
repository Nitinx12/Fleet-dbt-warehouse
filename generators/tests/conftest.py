"""Generator test config: folder markers + safe env defaults (no real secrets)."""

from __future__ import annotations

from pathlib import Path

import pytest

# Names match root tests/conftest.py; values are placeholders, never real credentials.
_TEST_ENV = {
    "MYSQL_HOST": "localhost",
    "MYSQL_PORT": "3306",
    "MYSQL_USER": "test",
    "MYSQL_PASSWORD": "test",
    "MYSQL_DATABASE": "fleet_registry",
    "MONGO_URI": "mongodb://localhost:27017/fleet_operations",
    "MONGO_DB_NAME": "fleet_operations",
    "PG_HOST": "localhost",
    "PG_PORT": "5432",
    "PG_USER": "test",
    "PG_PASSWORD": "test",
    "PG_DBNAME": "fleet_warehouse",
    "GEN_ALLOW_WRITE": "0",
    "GEN_ALLOWED_HOSTS": "localhost,127.0.0.1",
}


def pytest_configure(config: pytest.Config) -> None:
    """Register markers + load repo-root .env without overriding real env."""
    config.addinivalue_line("markers", "unit: fast, isolated, no I/O")
    config.addinivalue_line("markers", "integration: needs a throwaway database")
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parents[2]
    if (root / ".env").is_file():
        load_dotenv(dotenv_path=root / ".env", override=False)


@pytest.fixture(autouse=True)
def _safe_env(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """Provide placeholder env for unit tests; integration uses real env."""
    if request.node.get_closest_marker("integration"):
        return
    for key, value in _TEST_ENV.items():
        if key not in _REAL_ENV_SNAPSHOT:
            monkeypatch.setenv(key, value)


_REAL_ENV_SNAPSHOT = dict(__import__("os").environ)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Apply unit/integration markers from folder name."""
    for item in items:
        parts = {p.name for p in Path(str(item.fspath)).parents}
        if "integration" in parts:
            item.add_marker(pytest.mark.integration)
        else:
            item.add_marker(pytest.mark.unit)
