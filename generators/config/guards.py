"""Safety guards: write flag, host allow-list, delete limit; run before any write connection."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from generators.config.settings import Settings

# Exact messages from generators/README.md troubleshooting.
WRITE_FLAG_MSG = "GEN_ALLOW_WRITE=1 is required before the generator writes"
HOST_NOT_ALLOWED_MSG = "{system} host '{host}' is not in GEN_ALLOWED_HOSTS"
DELETE_LIMIT_MSG = "deleting {n} of {m} rows exceeds GEN_MAX_DELETE_PCT={pct}"
MISSING_ENV_MSG = "Missing required environment variables: {names}"


class GuardError(RuntimeError):
    """Raised when a safety guard refuses to proceed."""


def require_write_enabled(settings: Settings) -> None:
    """Refuse unless GEN_ALLOW_WRITE=1."""
    if not settings.allow_write:
        raise GuardError(WRITE_FLAG_MSG)


def require_host_allowed(settings: Settings, system: str, host: str) -> None:
    """Refuse unless this host is in GEN_ALLOWED_HOSTS."""
    if host.strip().lower() not in settings.allowed_hosts:
        raise GuardError(HOST_NOT_ALLOWED_MSG.format(system=system, host=host))


def mongo_hosts(uri: str) -> list[str]:
    """Extract every hostname from a MongoDB connection URI (no credentials returned)."""
    rest = uri
    if "://" in rest:
        rest = rest.split("://", 1)[1]
    if "@" in rest:
        rest = rest.rsplit("@", 1)[1]
    hostport = rest.split("/", 1)[0].split("?", 1)[0]
    hosts = []
    for part in hostport.split(","):
        part = part.strip()
        if not part:
            continue
        # strip optional port; keep bare IPv6 [::1]
        if part.startswith("["):
            hosts.append(part.split("]", 1)[0].lstrip("["))
        else:
            hosts.append(part.rsplit(":", 1)[0] if re.match(r".*:\d+$", part) else part)
    return hosts


def postgres_host(host: str) -> str:
    """Normalise a Postgres host (accepts a bare host or a URL)."""
    if "://" in host or host.startswith("postgres"):
        return urlsplit(host).hostname or host
    return host


def require_write_targets_allowed(settings: Settings) -> None:
    """Check write flag + allow-list for MySQL, MongoDB and any Postgres host."""
    require_write_enabled(settings)
    require_host_allowed(settings, "mysql", settings.mysql_host)
    for host in mongo_hosts(settings.mongo_uri):
        require_host_allowed(settings, "mongo", host)
    if settings.pg_host:
        require_host_allowed(settings, "postgres", postgres_host(settings.pg_host))


def require_read_host_allowed(settings: Settings, system: str, host: str) -> None:
    """Check allow-list for a read-only host."""
    require_host_allowed(settings, system, host)


def check_delete_limit(
    table: str,
    deleting: int,
    total: int,
    max_delete_pct: int,
    *,
    allow_bulk_delete: bool = False,
) -> None:
    """Refuse deletes above GEN_MAX_DELETE_PCT unless bulk_delete + flag."""
    if deleting < 0 or total < 0:
        raise GuardError(f"deleting {deleting} of {total} rows is invalid")
    if total == 0:
        return
    pct = (deleting / total) * 100.0
    if pct > max_delete_pct and not allow_bulk_delete:
        raise GuardError(
            DELETE_LIMIT_MSG.format(n=deleting, m=total, pct=max_delete_pct)
            + f" (table {table}; use bulk_delete with its flag)"
        )


def require_missing_env(names: list[str]) -> None:
    """Raise the standard missing-variables error."""
    if names:
        raise GuardError(MISSING_ENV_MSG.format(names=", ".join(names)))
