"""Optional live-model evaluation over golden questions; not used in CI."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from dashboard.ask import llm, runner, schema_context
from dashboard.ask.sql_guard import UNANSWERABLE

log = logging.getLogger(__name__)

_GOLDEN = Path(__file__).resolve().parent / "golden_questions.yml"


@dataclass(frozen=True)
class GoldenQuestion:
    id: str
    question: str
    sql: str
    expect_columns: tuple[str, ...]
    expect_row_count: int
    expect_value: tuple[str, object] | None = None


def load_golden_questions(path: Path | None = None) -> list[GoldenQuestion]:
    """Load recorded SQL and fixture expectations from YAML."""
    source = path or _GOLDEN
    document = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    raw_questions = document.get("questions")
    if not isinstance(raw_questions, list):
        raise TypeError("golden questions must be a list")

    questions: list[GoldenQuestion] = []
    for raw in raw_questions:
        if not isinstance(raw, dict):
            raise TypeError("golden question must be a mapping")
        expect_value_raw = raw.get("expect_value")
        expect_value: tuple[str, object] | None = None
        if expect_value_raw is not None:
            if not isinstance(expect_value_raw, dict):
                raise ValueError("expect_value must be a mapping")
            column = expect_value_raw.get("column")
            if not isinstance(column, str):
                raise ValueError("expect_value.column must be a string")
            expect_value = (column, expect_value_raw.get("value"))
        questions.append(
            GoldenQuestion(
                id=_required_str(raw, "id"),
                question=_required_str(raw, "question"),
                sql=_required_str(raw, "sql"),
                expect_columns=tuple(str(c) for c in raw.get("expect_columns", [])),
                expect_row_count=int(raw.get("expect_row_count", -1)),
                expect_value=expect_value,
            )
        )
    return questions


def _required_str(raw: dict[str, Any], name: str) -> str:
    value = raw.get(name)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string")
    return value


def check_result(question: GoldenQuestion, result: runner.RunResult) -> list[str]:
    """Return safe mismatch codes; never include result rows."""
    mismatches: list[str] = []
    if list(result.frame.columns) != list(question.expect_columns):
        mismatches.append("COLUMNS")
    if result.row_count != question.expect_row_count:
        mismatches.append("ROW_COUNT")
    if question.expect_value is not None:
        column, expected = question.expect_value
        if column not in result.frame.columns:
            mismatches.append("VALUE_COLUMN")
        elif result.frame.empty:
            mismatches.append("VALUE_EMPTY")
        elif result.frame[column].iloc[0] != expected:
            mismatches.append("VALUE")
    return mismatches


def run_eval() -> int:
    """Ask a live model each golden question and check safe result shape."""
    schema = schema_context.build_schema_context()
    failures = 0
    for question in load_golden_questions():
        try:
            generated = llm.generate_sql(question.question, schema)
            if generated == UNANSWERABLE:
                failures += 1
                log.info("%s FAIL UNANSWERABLE", question.id)
                continue
            result = runner.run_query(generated)
            mismatches = check_result(question, result)
            if mismatches:
                failures += 1
                log.info("%s FAIL %s", question.id, ",".join(mismatches))
            else:
                log.info("%s PASS", question.id)
        except llm.ModelBusyError as exc:
            failures += 1
            log.info("%s FAIL %s", question.id, exc.reason_code)
        except llm.ModelConfigError as exc:
            failures += 1
            log.info("%s FAIL %s", question.id, exc.reason_code)
        except runner.QueryError as exc:
            failures += 1
            log.info("%s FAIL %s", question.id, exc.reason_code or "QUERY_FAILED")
    return 1 if failures else 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    return run_eval()


if __name__ == "__main__":
    raise SystemExit(main())
