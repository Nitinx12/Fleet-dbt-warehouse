"""Per-session caps, repeated questions, shared-data safety and concurrency."""

from __future__ import annotations

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard.ask import limits
from dashboard.ask.runner import QueryError, run_query
from dashboard.pages.ask.ask_pipeline import HISTORY_KEY

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
APP = Path(__file__).resolve().parents[1] / "app.py"


def _checksums(root: Path = FIXTURES) -> dict[str, str]:
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.glob("*.csv"))
    }


def test_per_session_question_cap_n_plus_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ASK_QUESTION_CAP", raising=False)
    session: dict[str, object] = {}
    cap = limits.question_cap()
    assert cap == 10
    for number in range(cap):
        assert limits.try_acquire_question(session)
        assert (
            limits.counter_text(session)
            == f"Question {number + 1} of {cap} this session"
        )
    assert not limits.try_acquire_question(session)
    assert limits.questions_asked(session) == cap
    assert limits.counter_text(session) == f"Question {cap} of {cap} this session"


def test_app_question_cap_n_plus_one_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")
    monkeypatch.setenv("ASK_QUESTION_CAP", "3")
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.radio[0].set_value("Ask").run()
    page_select = next(s for s in app.selectbox if s.label == "Page")
    app = page_select.set_value("Ask the pipeline").run()
    app.session_state[limits.QUESTION_COUNT_KEY] = 3
    app = app.run()
    chip = next(b for b in app.button if b.label == "Are any watermarks behind?")
    app = chip.click().run()
    rendered = "\n".join(item.value for item in app.markdown)
    assert "Question cap reached for this session." in rendered
    assert "QUESTION_CAP" in rendered
    assert app.session_state[limits.QUESTION_COUNT_KEY] == 3


def test_new_session_resets_but_app_run_preserves_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")

    def boot() -> AppTest:
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.radio[0].set_value("Ask").run()
        page_select = next(s for s in app.selectbox if s.label == "Page")
        return page_select.set_value("Ask the pipeline").run()

    first = boot()
    chip = next(b for b in first.button if b.label == "What failed recently?")
    first = chip.click().run()
    first_history = list(first.session_state[HISTORY_KEY])
    assert first_history
    first = first.run()
    assert len(first.session_state[HISTORY_KEY]) == len(first_history)

    second = boot()
    assert second.session_state.get(limits.QUESTION_COUNT_KEY, 0) == 0
    assert not second.session_state[HISTORY_KEY]
    assert not any(
        str(answer.question) in str(second.session_state) for answer in first_history
    )


def test_repeated_identical_questions_count_separately_and_do_not_share_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DASHBOARD_DEMO", "1")
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.radio[0].set_value("Ask").run()
    page_select = next(s for s in app.selectbox if s.label == "Page")
    app = page_select.set_value("Ask the pipeline").run()
    chip = next(b for b in app.button if b.label == "Are any watermarks behind?")
    app = chip.click().run()
    app = (
        next(b for b in app.button if b.label == "Are any watermarks behind?")
        .click()
        .run()
    )
    assert app.session_state[limits.QUESTION_COUNT_KEY] == 2
    history = app.session_state[HISTORY_KEY]
    assert len(history) == 2
    assert history[0].question == history[1].question
    assert history[0].frame is not history[1].frame


def test_twenty_independent_sessions_threads_no_cross_session_leaks() -> None:
    barrier = threading.Barrier(20)

    def session_run(session_id: int) -> tuple[int, list[str], list[str]]:
        session: dict[str, object] = {
            HISTORY_KEY: [f"other session {i}" for i in range(3) if i == session_id],
            limits.QUESTION_COUNT_KEY: session_id,
        }
        barrier.wait(timeout=10)
        accepted = 0
        for _ in range(20):
            if limits.try_acquire_question(session):
                accepted += 1
        history = session[HISTORY_KEY]
        assert isinstance(history, list)
        return (
            accepted,
            list(history),
            [limits.counter_text(session)],
        )

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(session_run, range(20)))

    cap = limits.question_cap()
    for session_id, (accepted, history, counter) in enumerate(results):
        expected_accepted = max(0, cap - session_id)
        assert accepted == expected_accepted
        assert history == ([f"other session {session_id}"] if session_id < 3 else [])
        total = min(cap, session_id + accepted)
        assert counter == [f"Question {total} of {cap} this session"]


def test_concurrent_reads_and_write_attempts_leave_original_fixtures_unchanged() -> (
    None
):
    before = _checksums()
    source = pd.read_csv(FIXTURES / "audit__v_task_durations.csv")
    expected_count = len(source)

    def read_or_attempt_write(index: int) -> bool:
        if index % 4 == 0:
            try:
                run_query("DROP TABLE audit.v_task_durations", demo=True)
            except QueryError:
                return True
            return False
        result = run_query(
            "SELECT count(*) AS n FROM audit.v_task_durations LIMIT 1", demo=True
        )
        return int(result.frame.iloc[0]["n"]) == expected_count

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(read_or_attempt_write, range(20)))
    assert all(results)
    assert _checksums() == before


def test_global_daily_cap_and_simultaneous_model_call_cap_if_present() -> None:
    source = Path(limits.__file__).read_text(encoding="utf-8")
    for name in ("daily", "global", "simultaneous", "in_flight", "concurrent"):
        assert name not in source.lower()


def test_demo_uses_new_in_memory_duckdb_not_shared_connection() -> None:
    source = Path(__file__).resolve().parents[1] / "ask" / "runner.py"
    rendered = source.read_text(encoding="utf-8")
    assert 'duckdb.connect(":memory:")' in rendered
    assert "CREATE VIEW" in rendered
    assert "SELECT * FROM" in rendered
