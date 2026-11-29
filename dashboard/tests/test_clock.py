"""Dashboard display and filtering use the replay-aware clock only."""

from pathlib import Path

from dashboard.helpers.clock import now


def test_demo_clock_reads_fixture_as_of(monkeypatch) -> None:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")
    assert now().isoformat() == "2026-11-29T12:00:00+00:00"


def test_no_direct_wall_clock_outside_clock_and_tests() -> None:
    root = Path(__file__).resolve().parents[1]
    forbidden = ("datetime.now", "datetime.utcnow", "pd.Timestamp.now", "time.time")
    for path in root.rglob("*.py"):
        if path.name == "clock.py" or "tests" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        assert not any(value in source for value in forbidden), path
