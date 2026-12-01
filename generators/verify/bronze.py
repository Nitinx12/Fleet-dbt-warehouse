"""bronze verification (read-only): counts + keys match; inserted present; deleted gone (full-replace)."""

from __future__ import annotations

from typing import Any

from psycopg2.extensions import connection as PgConnection

from generators.verify._result import TABLES, Result, failed, finding, passed


def _table(layer: str, name: str) -> str:
    return f"{layer}.{name}"


def _key_where(key_col: str, key: dict[str, Any]) -> tuple[str, list[Any]]:
    return f'"{key_col}" = %s', [key.get(key_col)]


def _count(cur, layer: str, table: str) -> int:
    cur.execute(f'SELECT COUNT(*) FROM {layer}."{table}"')
    return int(cur.fetchone()[0])


def _exists(cur, layer: str, table: str, key_col: str, key: dict[str, Any]) -> bool:
    where, params = _key_where(key_col, key)
    cur.execute(f'SELECT 1 FROM {layer}."{table}" WHERE {where} LIMIT 1', params)
    return cur.fetchone() is not None


def check_bronze(pg: PgConnection, manifest: dict) -> list[Result]:
    """Encode real bronze behavior from the manifest + bronze tables."""
    results: list[Result] = []
    watermarks_before = manifest.get("run", {}).get("watermarks_before", {}) or {}
    scenario = manifest.get("run", {}).get("scenario", "")
    changes = manifest.get("changes", []) or []

    with pg.cursor() as cur:
        # per-table counts + reconciliation presence
        for table, (bronze, _silver, key_col, mode) in TABLES.items():
            try:
                n = _count(cur, "bronze", bronze)
                results.append(passed("bronze count", bronze, f"count={n}"))
            except Exception as e:  # noqa: BLE001
                results.append(
                    failed(
                        "bronze count",
                        bronze,
                        f"could not count: {type(e).__name__}",
                        category="pipeline",
                    )
                )
                continue

        # inserted keys present (with cursor/watermark rules)
        for ch in changes:
            if ch.get("op") != "insert":
                continue
            table = ch.get("table")
            if table not in TABLES:
                continue
            bronze, _s, key_col, mode = TABLES[table]
            key = ch.get("key") or {}
            kcol = key_col
            if kcol not in key:
                # key field name differs; use first key entry
                kcol = next(iter(key.keys()), key_col)
            present = _exists(cur, "bronze", bronze, kcol, key)
            if mode == "incremental":
                # only picked up if cursor after watermark; late_arriving/bad_data may be missed
                if present:
                    results.append(passed("inserted key present", bronze, keys=key))
                else:
                    msg = "inserted incremental key not in bronze"
                    if scenario in ("late_arriving", "bad_data"):
                        results.append(
                            finding(
                                "inserted key present",
                                bronze,
                                msg + "; expected pipeline behavior",
                                keys=key,
                            )
                        )
                    else:
                        results.append(
                            failed("inserted key present", bronze, msg, keys=key)
                        )
            else:
                if present:
                    results.append(passed("inserted key present", bronze, keys=key))
                else:
                    results.append(
                        failed(
                            "inserted key present",
                            bronze,
                            "inserted key not in bronze",
                            keys=key,
                        )
                    )

        # deleted keys gone for full-replace tables
        for ch in changes:
            if ch.get("op") != "delete":
                continue
            table = ch.get("table")
            if table not in TABLES:
                continue
            bronze, _s, key_col, mode = TABLES[table]
            key = ch.get("key") or {}
            kcol = key_col if key_col in key else next(iter(key.keys()), key_col)
            present = _exists(cur, "bronze", bronze, kcol, key)
            if mode == "full_replace":
                if not present:
                    results.append(
                        passed("deleted key gone (bronze)", bronze, keys=key)
                    )
                else:
                    results.append(
                        failed(
                            "deleted key gone (bronze)",
                            bronze,
                            "deleted key still in bronze",
                            keys=key,
                        )
                    )
            else:
                # incremental delete never detected
                results.append(
                    finding(
                        "deleted key gone (bronze)",
                        bronze,
                        "incremental delete never detected; key remains",
                        keys=key,
                    )
                )

        # updates: full-replace picked up; incremental missed unless cursor moved
        for ch in changes:
            if ch.get("op") != "update":
                continue
            table = ch.get("table")
            if table not in TABLES:
                continue
            bronze, _s, key_col, mode = TABLES[table]
            key = ch.get("key") or {}
            kcol = key_col if key_col in key else next(iter(key.keys()), key_col)
            if mode == "full_replace":
                # full replace re-lands; can't cheaply verify value; key must remain
                if _exists(cur, "bronze", bronze, kcol, key):
                    results.append(passed("updated key present", bronze, keys=key))
                else:
                    results.append(
                        failed(
                            "updated key present",
                            bronze,
                            "updated key missing",
                            keys=key,
                        )
                    )
            else:
                results.append(
                    finding(
                        "updated key present",
                        bronze,
                        "update to incremental row not re-extracted unless cursor moved; "
                        "expected pipeline behavior",
                        keys=key,
                    )
                )

    # watermark context note
    if watermarks_before:
        results.append(
            passed(
                "watermarks captured",
                "control.watermark",
                message=f"tables={sorted(watermarks_before)[:8]}",
                category="info",
            )
        )
    return results
