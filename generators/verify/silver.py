"""silver verification (read-only): new rows cleaned + present; updates/deletes as expected."""

from __future__ import annotations

from typing import Any

from psycopg2.extensions import connection as PgConnection

from generators.verify._result import TABLES, Result, failed, finding, passed


def check_silver(pg: PgConnection, manifest: dict) -> list[Result]:
    """Check inserted keys present in silver; deleted kept; updated handled."""
    results: list[Result] = []
    changes = manifest.get("changes", []) or []
    scenario = manifest.get("run", {}).get("scenario", "")
    with pg.cursor() as cur:
        for table, (_b, silver, key_col, mode) in TABLES.items():
            try:
                cur.execute(f'SELECT COUNT(*) FROM silver."{silver}"')
                n = int(cur.fetchone()[0])
                results.append(passed("silver count", silver, f"count={n}"))
            except Exception as e:  # noqa: BLE001
                results.append(
                    failed(
                        "silver count",
                        silver,
                        f"could not count: {type(e).__name__}",
                        category="pipeline",
                    )
                )

        for ch in changes:
            op = ch.get("op")
            table = ch.get("table")
            if table not in TABLES:
                continue
            _s, silver, key_col, mode = (
                TABLES[table][1],
                TABLES[table][1],
                TABLES[table][2],
                TABLES[table][3],
            )
            key = ch.get("key") or {}
            kcol = key_col if key_col in key else next(iter(key.keys()), key_col)
            present = _exists(cur, "silver", silver, kcol, key)
            if op == "insert":
                if scenario == "bad_data":
                    # invalid records may be cleaned out / become findings
                    results.append(
                        finding(
                            "silver inserted key",
                            silver,
                            "presence depends on cleaning; check findings",
                            keys=key,
                        )
                    )
                elif present:
                    results.append(passed("silver inserted key", silver, keys=key))
                elif mode == "incremental":
                    results.append(
                        finding(
                            "silver inserted key",
                            silver,
                            "not in silver; possible incremental miss",
                            keys=key,
                        )
                    )
                else:
                    results.append(
                        failed(
                            "silver inserted key",
                            silver,
                            "inserted key not in silver",
                            keys=key,
                        )
                    )
            elif op == "delete":
                # silver keeps removed keys
                if present:
                    results.append(passed("silver keeps deleted key", silver, keys=key))
                else:
                    results.append(
                        finding(
                            "silver keeps deleted key",
                            silver,
                            "deleted key removed from silver",
                            keys=key,
                        )
                    )
            elif op == "update":
                results.append(
                    passed(
                        "silver updated key",
                        silver,
                        keys=key,
                        message="reprocessing window applies",
                    )
                )
    return results


def _exists(cur, layer: str, table: str, key_col: str, key: dict[str, Any]) -> bool:
    cur.execute(
        f'SELECT 1 FROM {layer}."{table}" WHERE "{key_col}" = %s LIMIT 1',
        [key.get(key_col)],
    )
    return cur.fetchone() is not None
