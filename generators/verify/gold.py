"""gold verification (read-only): dimensions present; dim_customers reflects changes."""

from __future__ import annotations

from psycopg2.extensions import connection as PgConnection

from generators.verify._result import DIMS, FACTS, Result, failed, finding, passed


def check_gold(pg: PgConnection, manifest: dict) -> list[Result]:
    """Check gold dimensions + facts exist; dim_customers reflects customer changes."""
    results: list[Result] = []
    changes = manifest.get("changes", []) or []
    with pg.cursor() as cur:
        for dim in DIMS:
            try:
                cur.execute(f'SELECT COUNT(*) FROM gold."{dim}"')
                n = int(cur.fetchone()[0])
                results.append(passed("gold dimension", dim, f"count={n}"))
            except Exception as e:  # noqa: BLE001
                results.append(
                    failed(
                        "gold dimension",
                        dim,
                        f"missing/unreadable: {type(e).__name__}",
                        category="pipeline",
                    )
                )
        for fact in FACTS:
            try:
                cur.execute(f'SELECT COUNT(*) FROM gold."{fact}"')
                n = int(cur.fetchone()[0])
                results.append(passed("gold fact", fact, f"count={n}"))
            except Exception as e:  # noqa: BLE001
                results.append(
                    failed(
                        "gold fact",
                        fact,
                        f"missing/unreadable: {type(e).__name__}",
                        category="pipeline",
                    )
                )

        # dim_customers: inserted customers appear; deleted kept (silver keeps); unknown member exists
        cur.execute(
            "SELECT 1 FROM gold.dim_customers WHERE customer_id = %s LIMIT 1", ["-1"]
        )
        has_unknown = cur.fetchone() is not None
        results.append(
            passed(
                "dim_customers unknown member",
                "dim_customers",
                "present" if has_unknown else "missing",
            )
            if has_unknown
            else failed(
                "dim_customers unknown member",
                "dim_customers",
                "Unknown member -1 missing",
                category="pipeline",
            )
        )

        for ch in changes:
            if ch.get("table") != "customers":
                continue
            key = ch.get("key") or {}
            cid = key.get("customer_id")
            if not cid:
                continue
            cur.execute(
                "SELECT 1 FROM gold.dim_customers WHERE customer_id = %s LIMIT 1", [cid]
            )
            present = cur.fetchone() is not None
            if ch.get("op") == "insert":
                results.append(
                    passed(
                        "dim_customers inserted",
                        "dim_customers",
                        keys=[{"customer_id": cid}],
                    )
                    if present
                    else failed(
                        "dim_customers inserted",
                        "dim_customers",
                        "inserted customer not in dim_customers",
                        keys=[{"customer_id": cid}],
                    )
                )
            elif ch.get("op") == "delete":
                # silver keeps; gold SCD1 rebuilt from silver; deleted source kept
                results.append(
                    finding(
                        "dim_customers deleted",
                        "dim_customers",
                        "deleted source customer; silver/gold keep row; expected pipeline behavior",
                        keys=[{"customer_id": cid}],
                    )
                )
    return results
