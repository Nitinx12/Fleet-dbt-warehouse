"""Ask read-only questions about pipeline health; SQL always passes the guard."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard import config
from dashboard.ask import charts, limits, llm, runner, schema_context
from dashboard.ask.charts import ChartKind
from dashboard.ask.sql_guard import UNANSWERABLE, GuardResult
from dashboard.components.kpi import escape
from dashboard.data import registry
from dashboard.helpers import charts as chart_render
from dashboard.helpers import components
from dashboard.helpers.clock import now as dashboard_now
from dashboard.helpers.format import format_ist

HISTORY_KEY = "ask_history"
_RECORDED_DIR = Path(__file__).resolve().parents[2] / "ask" / "recorded"

STANDALONE = True

_SUGGESTIONS = (
    (
        "watermarks_behind",
        "Are any watermarks behind?",
        "watermarks_behind.sql",
    ),
    ("failed_recently", "What failed recently?", "failed_recently.sql"),
    ("failing_dbt_tests", "Which dbt tests are failing?", "failing_dbt_tests.sql"),
)

_SAFE_ERRORS = {
    "MODEL_BUSY": "The model is busy. Try again later.",
    "MODEL_NOT_CONFIGURED": (
        "The model is not configured. Use a suggestion chip or add [llm] secrets."
    ),
    "QUESTION_TOO_LONG": "The question is too long. Ask a shorter question.",
    "UNANSWERABLE": "This question cannot be answered from the allowlisted views.",
    "QUESTION_CAP": "Question cap reached for this session.",
    "EMPTY_INPUT": "Enter a question about pipeline health.",
    "QUERY_FAILED": "The query could not run safely. Check the shown SQL if available.",
    "QUERY_TIMEOUT": "The query timed out safely. Try a narrower question.",
    "CONFIG_MISSING": "Read-only dashboard database secrets are missing.",
    "CONTRACT_INVALID": "Dashboard view contracts are invalid.",
    "FIXTURE_MISSING": "Recorded demo data is missing.",
    "RECORDED_MISSING": "Recorded SQL for this suggestion is missing.",
}


@dataclass
class AskAnswer:
    question: str
    sql: str | None = None
    frame: pd.DataFrame | None = None
    caption: str = ""
    views: tuple[str, ...] = ()
    applied_limit: int = 0
    read_at: datetime | None = None
    row_count: int = 0
    truncated: bool = False
    notice: str = ""
    recorded: bool = False
    error: str | None = None
    reason: str | None = None
    retry_after: float | None = None

    @property
    def guard_badge(self) -> str:
        return GuardResult(
            ok=True,
            sql=self.sql or "",
            views=self.views,
            applied_limit=self.applied_limit,
        ).badge


def _history() -> list[AskAnswer]:
    history = st.session_state.setdefault(HISTORY_KEY, [])
    if not isinstance(history, list):
        history = []
        st.session_state[HISTORY_KEY] = history
    return history


def _append(answer: AskAnswer) -> None:
    _history().append(answer)


def _append_error(question: str, reason: str, *, recorded: bool = False) -> None:
    message = _SAFE_ERRORS.get(
        reason, "No answer available from the allowlisted views."
    )
    _append(
        AskAnswer(
            question=question,
            error=message,
            reason=reason,
            recorded=recorded,
        )
    )


def _retry_after_text(value: float) -> str:
    return f"Retry after {value:g} s."


def _run_and_append(question: str, sql: str, *, recorded: bool = False) -> None:
    try:
        result = runner.run_query(sql)
    except runner.QueryError as exc:
        reason = exc.reason_code or "QUERY_FAILED"
        _append_error(question, reason, recorded=recorded)
        return
    except (OSError, ValueError, TypeError, RuntimeError):
        _append_error(question, "QUERY_FAILED", recorded=recorded)
        return

    _append(
        AskAnswer(
            question=question,
            sql=result.sql,
            frame=result.frame,
            caption=charts.build_caption(result.frame),
            views=result.views,
            applied_limit=result.applied_limit,
            read_at=result.read_at,
            row_count=result.row_count,
            truncated=result.truncated,
            notice=result.notice,
            recorded=recorded,
        )
    )


def answer_question(
    question: str,
    *,
    recorded_sql: str | None = None,
    recorded: bool = False,
) -> None:
    """Answer one untrusted question; recorded SQL never calls the model."""
    cleaned = question.strip() if isinstance(question, str) else ""
    if not cleaned:
        _append_error(cleaned, "EMPTY_INPUT", recorded=recorded)
        return
    if not limits.try_acquire_question(st.session_state):
        _append_error(cleaned, "QUESTION_CAP", recorded=recorded)
        return

    if recorded_sql is not None:
        _run_and_append(cleaned, recorded_sql, recorded=True)
        return

    try:
        generated = llm.generate_sql(cleaned, schema_context.build_schema_context())
    except llm.ModelBusyError as exc:
        answer = AskAnswer(
            question=cleaned,
            error=_SAFE_ERRORS.get(exc.reason_code, _SAFE_ERRORS["MODEL_BUSY"]),
            reason=exc.reason_code,
            recorded=recorded,
        )
        if exc.retry_after is not None:
            answer.error = (
                (answer.error or "") + " " + _retry_after_text(exc.retry_after)
            )
            answer.retry_after = exc.retry_after
        _append(answer)
        return
    except llm.ModelConfigError:
        _append_error(cleaned, "MODEL_NOT_CONFIGURED", recorded=recorded)
        return
    except registry.ContractError:
        _append_error(cleaned, "CONTRACT_INVALID", recorded=recorded)
        return

    if generated == UNANSWERABLE:
        _append_error(cleaned, "UNANSWERABLE")
        return
    _run_and_append(cleaned, generated)


def _recorded_sql(filename: str) -> str:
    path = _RECORDED_DIR / filename
    return path.read_text(encoding="utf-8")


def _answer_recorded(question: str, filename: str) -> None:
    try:
        sql = _recorded_sql(filename)
    except OSError:
        if not limits.try_acquire_question(st.session_state):
            _append_error(question, "QUESTION_CAP", recorded=True)
        else:
            _append_error(question, "RECORDED_MISSING", recorded=True)
        return
    answer_question(question, recorded_sql=sql, recorded=True)


def _render_header() -> None:
    demo = config.demo_enabled()
    pill_key = "replay" if demo else "live"
    pill_label = "REPLAY" if demo else "LIVE"
    pill = components.state_pill_html(pill_key, pill_label)
    data_as_of = escape(format_ist(dashboard_now()))
    data_chip = f'<span class="fw-chip">Data as of {data_as_of}</span>'
    tz_chip = f'<span class="fw-chip">{escape(config.DISPLAY_TZ_LABEL)}</span>'
    st.html(f'<div class="fw-header-meta">{pill}{data_chip}{tz_chip}</div>')
    if demo:
        st.caption("Replay of recorded data, not live")


def _render_caption(text: str, class_name: str = "fw-caption") -> None:
    st.html(f'<div class="{class_name}">{escape(text)}</div>')


def _render_answer(answer: AskAnswer, index: int) -> None:
    with st.container(border=True):
        st.text(answer.question)
        if answer.error:
            message = answer.error
            if (
                answer.retry_after is not None
                and _retry_after_text(answer.retry_after) not in message
            ):
                message = f"{message} {_retry_after_text(answer.retry_after)}"
            components.error_state(message, reason=answer.reason)
            return

        frame = answer.frame if answer.frame is not None else pd.DataFrame()
        _render_caption(answer.caption)

        plan = charts.choose_chart(frame)
        if plan.kind is not ChartKind.TABLE:
            fig = charts.make_figure(frame, plan)
            if fig is not None:
                chart_render.render(fig, key=f"ask_chart_{index}")

        st.dataframe(charts.display_frame(frame), width="stretch", hide_index=True)

        if answer.truncated:
            components.state_pill("warn", "Truncated result reached LIMIT")
        if answer.notice:
            st.caption(answer.notice)
        if answer.read_at is not None:
            _render_caption(format_ist(answer.read_at), class_name="fw-caption")
        if answer.recorded:
            _render_caption("Recorded SQL suggestion", class_name="fw-caption")

        with st.expander("Show SQL", expanded=False):
            components.state_pill("ok", answer.guard_badge)
            st.code(answer.sql or "", language="sql")


def render() -> None:
    """Render the standalone Ask the pipeline page."""
    st.title("Ask the pipeline")
    _render_caption(
        "Ask read-only questions over allowlisted pipeline-health views.",
        class_name="fw-purpose",
    )
    _render_header()

    st.markdown("#### Suggestions")
    chip_columns = st.columns(3)
    for index, (key, question, filename) in enumerate(_SUGGESTIONS):
        with chip_columns[index % 3]:
            if st.button(question, key=f"ask_chip_{key}", width="stretch"):
                _answer_recorded(question, filename)

    with st.form("ask_pipeline_form", clear_on_submit=True):
        question = st.text_input(
            "Ask the pipeline",
            placeholder="Ask about runs, tests, watermarks, or errors",
            key="ask_question_input",
        )
        submitted = st.form_submit_button("Ask")
    if submitted:
        answer_question(question)

    _render_caption("Answers can be wrong; check the shown SQL.", class_name="fw-note")
    st.caption(limits.counter_text(st.session_state))

    for index, answer in enumerate(_history()):
        _render_answer(answer, index)
