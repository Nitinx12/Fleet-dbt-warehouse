"""Per-session Ask the pipeline question limits."""

from __future__ import annotations

import os
from typing import Any

QUESTION_COUNT_KEY = "ask_question_count"
QUESTION_CAP_DEFAULT = 10


def question_cap() -> int:
    """Return configured per-session cap, defaulting to ten questions."""
    raw = os.environ.get("ASK_QUESTION_CAP", str(QUESTION_CAP_DEFAULT)).strip()
    try:
        value = int(raw)
    except ValueError:
        return QUESTION_CAP_DEFAULT
    if value < 1:
        return QUESTION_CAP_DEFAULT
    return value


def questions_asked(session_state: Any) -> int:
    """Return accepted questions in this session."""
    raw = session_state.get(QUESTION_COUNT_KEY, 0)
    if isinstance(raw, bool):
        return 0
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return 0


def can_ask(session_state: Any) -> bool:
    """Whether another question may start."""
    return questions_asked(session_state) < question_cap()


def try_acquire_question(session_state: Any) -> bool:
    """Reserve one question slot for an ordinary Streamlit rerun."""
    if not can_ask(session_state):
        return False
    session_state[QUESTION_COUNT_KEY] = questions_asked(session_state) + 1
    return True


def counter_text(session_state: Any) -> str:
    """Render the per-session question counter."""
    cap = question_cap()
    used = min(questions_asked(session_state), cap)
    return f"Question {used} of {cap} this session"
