"""Verify the weekly task uses the previous completed week in India time."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
from helpers.scripts import weekly_report


@pytest.mark.unit
@pytest.mark.parametrize(
    ("run_after", "week_start", "week_end"),
    [
        ("2026-12-20T18:29:59+00:00", "2026-12-07", "2026-12-14"),
        ("2026-12-20T18:30:00+00:00", "2026-12-14", "2026-12-21"),
        ("2026-12-25T07:00:00+00:00", "2026-12-14", "2026-12-21"),
    ],
)
def test_weekly_report_uses_previous_complete_week(
    monkeypatch: pytest.MonkeyPatch, run_after: str, week_start: str, week_end: str
) -> None:
    """Use the same boundaries for scheduled runs, manual previews and retries."""
    artifact_paths = []

    def run(argv: list[str], timeout: int) -> None:
        assert argv[4:6] == ["run-operation", "weekly_fleet_report"]
        assert argv[argv.index("--target") + 1] == "ci"
        assert json.loads(argv[argv.index("--args") + 1]) == {
            "week_start": week_start,
            "week_end": week_end,
        }
        output = Path(argv[argv.index("--target-path") + 1])
        assert output.is_dir()
        assert timeout == 240
        artifact_paths.append(output)

    monkeypatch.setenv("DBT_TARGET", "ci")
    monkeypatch.setattr(weekly_report, "run_command", run)
    weekly_report.run_weekly_report(datetime.fromisoformat(run_after))

    assert len(artifact_paths) == 1
    assert not artifact_paths[0].exists()
