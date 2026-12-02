"""bulk_delete scenario: delete many rows at once; needs explicit flag past the limit."""

from __future__ import annotations

from pymongo.database import Database
from pymysql.connections import Connection

from generators.config import guards
from generators.config.settings import Settings
from generators.core.changes import Change
from generators.scenarios.base import (
    PlannedAction,
    ScenarioPlan,
    SourceSnapshot,
    execute,
)

SCENARIO = "bulk_delete"
DEFAULT_TABLE = "maintenance_records"


def build_plan(
    settings: Settings,
    snapshot: SourceSnapshot,
    *,
    seed: int | None = None,
    scale: str | None = None,
    allow_bulk_delete: bool = False,
    table: str = DEFAULT_TABLE,
    fraction: float = 0.5,
) -> ScenarioPlan:
    """Plan deleting a large share of one table; refuses unless allow_bulk_delete."""
    seed = settings.default_seed if seed is None else seed
    scale = settings.check_scale(scale or settings.default_scale)
    plan = ScenarioPlan(scenario=SCENARIO, seed=seed, scale=scale)
    key_col = _key_col(table)
    keys = sorted(snapshot.state(table).keys)
    total = snapshot.state(table).count
    n = max(0, min(len(keys), int(len(keys) * fraction)))
    guards.check_delete_limit(
        table,
        n,
        total or len(keys),
        settings.max_delete_pct,
        allow_bulk_delete=allow_bulk_delete,
    )
    for key in keys[:n]:
        plan.actions.append(
            PlannedAction(kind="delete", table=table, key={key_col: key})
        )
    if not allow_bulk_delete and n:
        plan.notes.append(
            "would exceed GEN_MAX_DELETE_PCT; refused without allow_bulk_delete"
        )
    return plan


def _key_col(table: str) -> str:
    """Primary key column; leaf tables only (referenced rows would orphan)."""
    keys = {
        "maintenance_records": "maintenance_id",
        "safety_incidents": "incident_id",
        "delivery_events": "event_id",
    }
    if table not in keys:
        raise ValueError(
            f"bulk_delete supports only {', '.join(sorted(keys))}; "
            f"got {table!r} (orphans belong to bad_data)"
        )
    return keys[table]


def run(
    settings: Settings,
    mysql_conn: Connection,
    mongo_db: Database,
    *,
    seed: int | None = None,
    scale: str | None = None,
    allow_bulk_delete: bool = False,
    table: str = DEFAULT_TABLE,
) -> list[Change]:
    """Gather snapshot, build + execute bulk-delete plan."""
    from generators.scenarios.base import gather_snapshot

    snapshot = gather_snapshot(mysql_conn, mongo_db)
    plan = build_plan(
        settings,
        snapshot,
        seed=seed,
        scale=scale,
        allow_bulk_delete=allow_bulk_delete,
        table=table,
    )
    return execute(plan, mysql_conn, mongo_db)
