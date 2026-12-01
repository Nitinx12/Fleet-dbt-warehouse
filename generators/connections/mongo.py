"""Guarded write connection to MongoDB (PyMongo); values are written as strings."""

from __future__ import annotations

from typing import Any

from pymongo import MongoClient
from pymongo.database import Database

from generators.config import guards
from generators.config.settings import Settings


def connect_write(settings: Settings) -> Database:
    """Open a guarded Mongo database handle; guards run BEFORE connecting."""
    guards.require_write_enabled(settings)
    for host in guards.mongo_hosts(settings.mongo_uri):
        guards.require_host_allowed(settings, "mongo", host)
    client: MongoClient = MongoClient(settings.mongo_uri)
    client.admin.command("ping")
    return client[settings.mongo_db_name]


def safe_host_summary(settings: Settings) -> dict[str, Any]:
    """Non-secret resolved target; no credentials from the URI."""
    return {
        "system": "mongo",
        "hosts": guards.mongo_hosts(settings.mongo_uri),
        "database": settings.mongo_db_name,
    }
