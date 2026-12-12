"""Validate that model-written SQL is one safe read-only query over allowlisted views."""

from __future__ import annotations

import os
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.qualify import qualify
from sqlglot.tokens import Tokenizer

from dashboard.data import registry

DIALECT = "postgres"
DEFAULT_MAX_ROWS = 200
MAX_SQL_LENGTH = 20_000
UNANSWERABLE = "UNANSWERABLE"

SAFE_FUNCTIONS = frozenset(
    {
        "count",
        "sum",
        "avg",
        "min",
        "max",
        "round",
        "coalesce",
        "date_trunc",
        "extract",
        "lower",
        "upper",
        "now",
        "cast",
    }
)

_SCHEMA_TYPES = {
    "text": "TEXT",
    "int": "INT",
    "bigint": "BIGINT",
    "timestamp": "TIMESTAMP",
    "numeric": "NUMERIC",
    "bool": "BOOLEAN",
}

_SYSTEM_SCHEMAS = frozenset({"information_schema"})
_DISALLOWED_SCHEMA_PREFIXES = ("pg_",)
_FORBIDDEN_EXTRA_EXPRESSIONS = tuple(
    expression_type
    for expression_type in (
        getattr(exp, "Call", None),
        getattr(exp, "Do", None),
    )
    if isinstance(expression_type, type)
)


@dataclass(frozen=True)
class GuardResult:
    """Validation outcome; rejected results never carry executable SQL."""

    ok: bool
    sql: str | None = None
    reason: str | None = None
    views: tuple[str, ...] = ()
    applied_limit: int = 0

    @property
    def reason_code(self) -> str | None:
        return self.reason

    @property
    def badge(self) -> str:
        if not self.ok:
            return f"Guard rejected: {self.reason or 'UNKNOWN'}"
        views = ", ".join(self.views) if self.views else "no views"
        return f"Guard passed: SELECT only, {views}, LIMIT {self.applied_limit}"


def _reject(reason: str) -> GuardResult:
    return GuardResult(ok=False, reason=reason)


def _max_rows(value: int | None = None) -> int:
    if value is None:
        raw = os.environ.get("ASK_MAX_ROWS", str(DEFAULT_MAX_ROWS)).strip()
        try:
            value = int(raw)
        except ValueError as exc:
            raise ValueError("ASK_MAX_ROWS must be a positive integer") from exc
    if isinstance(value, bool) or value < 1:
        raise ValueError("max_rows must be a positive integer")
    return int(value)


def _schema() -> dict[str, dict[str, dict[str, str]]]:
    schema: dict[str, dict[str, dict[str, str]]] = {}
    for view, spec in registry.load_views().items():
        schema_name, table_name = view.split(".", 1)
        columns = {
            column: _SCHEMA_TYPES.get(column_type, "TEXT")
            for column, column_type in spec.columns.items()
        }
        schema.setdefault(schema_name, {})[table_name] = columns
    return schema


def _allowed_views() -> dict[str, registry.ViewSpec]:
    return registry.load_views()


def _function_name(func: exp.Func) -> str:
    if isinstance(func, exp.Anonymous):
        return str(func.name).lower()
    name = str(func.sql_name()).lower()
    aliases = {
        "current_timestamp": "now",
        "date_trunc": "date_trunc",
        "timestamp_trunc": "date_trunc",
    }
    return aliases.get(name, name)


def _has_comment(sql: str) -> bool:
    try:
        tokens = Tokenizer().tokenize(sql)
    except SqlglotError:
        return False
    return any(token.comments for token in tokens)


def _contains_forbidden(expression: exp.Expression) -> bool:
    forbidden_types: tuple[type[exp.Expression], ...] = (
        exp.DML,
        exp.DDL,
        exp.Command,
        exp.Copy,
        exp.Set,
        exp.Transaction,
        exp.Subquery,
        exp.Lateral,
        *_FORBIDDEN_EXTRA_EXPRESSIONS,
    )
    return any(isinstance(node, forbidden_types) for node in expression.walk())


def _cte_names(expression: exp.Expression) -> set[str]:
    names: set[str] = set()
    for cte in expression.find_all(exp.CTE):
        name = cte.alias_or_name
        if name:
            names.add(str(name).lower())
    return names


def _validate_tables(expression: exp.Expression) -> GuardResult | tuple[str, ...]:
    allowed = _allowed_views()
    cte_names = _cte_names(expression)
    views_seen: list[str] = []

    for table in expression.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            return _reject("TABLE_FUNCTION")

        name = str(table.name or "").lower()
        schema_name = str(table.db or "").lower()
        catalog = str(table.catalog or "").lower()

        if catalog:
            return _reject("CATALOG_QUALIFIED")

        if (
            name in cte_names
            and not schema_name
            and not isinstance(table.this, exp.Func)
        ):
            continue

        if not schema_name or not name:
            return _reject("NOT_FULLY_QUALIFIED")
        if schema_name in _SYSTEM_SCHEMAS or schema_name.startswith(
            _DISALLOWED_SCHEMA_PREFIXES
        ):
            return _reject("SYSTEM_CATALOG")
        if schema_name.startswith("pg_") or name.startswith("pg_"):
            return _reject("SYSTEM_CATALOG")

        full_name = f"{schema_name}.{name}"
        if full_name not in allowed:
            return _reject("TABLE_NOT_ALLOWED")
        views_seen.append(full_name)

    if not views_seen:
        return _reject("NO_ALLOWLISTED_VIEW")
    return tuple(sorted(set(views_seen)))


def _reject_star_and_bad_columns(expression: exp.Expression) -> GuardResult | None:
    for star in expression.find_all(exp.Star):
        parent = star.parent
        if isinstance(parent, exp.Count) and parent.this is star:
            continue
        return _reject("SELECT_STAR")

    for column in expression.find_all(exp.Column):
        if isinstance(column.this, exp.Star):
            return _reject("SELECT_STAR")
        column_schema = str(column.db or "").lower()
        column_catalog = str(column.catalog or "").lower()
        if column_catalog:
            return _reject("CATALOG_QUALIFIED")
        if column_schema in _SYSTEM_SCHEMAS or column_schema.startswith(
            _DISALLOWED_SCHEMA_PREFIXES
        ):
            return _reject("SYSTEM_CATALOG")
    return None


def _reject_forbidden_functions(expression: exp.Expression) -> GuardResult | None:
    for func in expression.find_all(exp.Func):
        if isinstance(func, exp.Binary | exp.Unary):
            continue
        if _function_name(func) not in SAFE_FUNCTIONS:
            return _reject("FUNCTION_NOT_ALLOWED")
    for expression_type_name in (
        "CurrentUser",
        "CurrentRole",
        "CurrentSchema",
        "CurrentCatalog",
        "CurrentDatabase",
        "CurrentVersion",
        "CurrentDate",
        "CurrentTime",
        "CurrentTimestampLTZ",
        "CurrentTimestampTZ",
        "SessionUser",
    ):
        expression_type = getattr(exp, expression_type_name, None)
        if isinstance(expression_type, type) and expression.find(expression_type):
            return _reject("FUNCTION_NOT_ALLOWED")
    return None


def _validate_columns(expression: exp.Expression) -> GuardResult | None:
    try:
        qualify(
            expression.copy(),
            dialect=DIALECT,
            schema=_schema(),
            validate_qualify_columns=True,
        )
    except SqlglotError as exc:
        message = str(exc)
        if "Unknown column" in message or (
            "Column" in message and "could not be resolved" in message
        ):
            return _reject("UNKNOWN_COLUMN")
        if "Unknown table" in message or (
            "Table" in message and "could not be resolved" in message
        ):
            return _reject("UNKNOWN_VIEW")
        return _reject("INVALID_QUERY")
    return None


def _apply_limit(expression: exp.Select, max_rows: int) -> GuardResult | int:
    if expression.args.get("fetch"):
        return _reject("INVALID_LIMIT")

    limit = expression.args.get("limit")
    if limit is None:
        expression.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
        return max_rows

    if not isinstance(limit, exp.Limit):
        return _reject("INVALID_LIMIT")

    literal = limit.expression
    if not isinstance(literal, exp.Literal) or not literal.is_int:
        return _reject("INVALID_LIMIT")
    try:
        requested = int(str(literal.this))
    except ValueError:
        return _reject("INVALID_LIMIT")
    if requested < 0:
        return _reject("INVALID_LIMIT")

    applied = min(requested, max_rows)
    if requested > max_rows:
        limit.set("expression", exp.Literal.number(max_rows))
    return applied


def validate_sql(sql: str, *, max_rows: int | None = None) -> GuardResult:
    """Return safe PostgreSQL SQL or a stable rejection reason code."""
    try:
        cap = _max_rows(max_rows)
    except ValueError:
        return _reject("INVALID_LIMIT")

    if not isinstance(sql, str):
        return _reject("UNPARSEABLE")
    if not sql.strip():
        return _reject("EMPTY_INPUT")
    if "\x00" in sql:
        return _reject("UNPARSEABLE")
    if len(sql) > MAX_SQL_LENGTH:
        return _reject("TOO_LONG")
    if _has_comment(sql):
        return _reject("COMMENT_NOT_ALLOWED")

    try:
        statements = sqlglot.parse(sql, read=DIALECT)
    except SqlglotError:
        return _reject("UNPARSEABLE")

    if len(statements) > 1:
        return _reject("MULTI_STATEMENT")
    if not statements or statements[0] is None:
        return _reject("UNPARSEABLE")

    expression = statements[0]
    if not isinstance(expression, exp.Select):
        return _reject("NOT_SELECT")
    if expression.args.get("into"):
        return _reject("NOT_SELECT")
    if expression.args.get("lock"):
        return _reject("FORBIDDEN_CLAUSE")

    cte_problem = _check_ctes(expression)
    if cte_problem is not None:
        return cte_problem

    if _contains_forbidden(expression):
        if any(isinstance(node, exp.Subquery) for node in expression.walk()):
            return _reject("SUBQUERY_NOT_ALLOWED")
        if any(isinstance(node, exp.DML | exp.DDL) for node in expression.walk()):
            return _reject("NOT_SELECT")
        return _reject("FORBIDDEN_STATEMENT")

    star_problem = _reject_star_and_bad_columns(expression)
    if star_problem is not None:
        return star_problem

    function_problem = _reject_forbidden_functions(expression)
    if function_problem is not None:
        return function_problem

    table_result = _validate_tables(expression)
    if isinstance(table_result, GuardResult):
        return table_result

    column_problem = _validate_columns(expression)
    if column_problem is not None:
        return column_problem

    limit_result = _apply_limit(expression, cap)
    if isinstance(limit_result, GuardResult):
        return limit_result

    for timestamp in expression.find_all(exp.CurrentTimestamp):
        timestamp.replace(exp.Anonymous(this="now"))

    safe_sql = expression.sql(dialect=DIALECT)
    return GuardResult(
        ok=True,
        sql=safe_sql,
        views=table_result,
        applied_limit=limit_result,
    )


def _check_ctes(expression: exp.Expression) -> GuardResult | None:
    for cte in expression.find_all(exp.CTE):
        if not isinstance(cte.this, exp.Select):
            return _reject("NOT_SELECT")
    return None
