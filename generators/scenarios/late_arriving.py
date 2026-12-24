"""late_arriving scenario: rows dated at or before the current watermark."""

from __future__ import annotations

from pymongo.database import Database
from pymysql.connections import Connection

from generators.config.settings import Settings
from generators.core.changes import Change
from generators.scenarios import daily
from generators.scenarios.base import ScenarioPlan, SourceSnapshot, execute

SCENARIO = "late_arriving"


def build_plan(
    settings: Settings,
    snapshot: SourceSnapshot,
    *,
    seed: int | None = None,
    scale: str | None = None,
) -> ScenarioPlan:
    """Daily-shaped plan but cursor dates go back to/at/before the watermark."""
    plan = daily.build_plan(
        settings, snapshot, seed=seed, scale=scale, late_arriving=True
    )
    plan.scenario = SCENARIO
    plan.notes.append(
        "incremental rows at or before the watermark are eligible within the contract lookback"
    )
    return plan


def run(
    settings: Settings,
    mysql_conn: Connection,
    mongo_db: Database,
    *,
    seed: int | None = None,
    scale: str | None = None,
) -> list[Change]:
    """Gather snapshot, build late-arriving plan, execute."""
    from generators.scenarios.base import gather_snapshot

    snapshot = gather_snapshot(mysql_conn, mongo_db)
    plan = build_plan(settings, snapshot, seed=seed, scale=scale)
    return execute(plan, mysql_conn, mongo_db)
