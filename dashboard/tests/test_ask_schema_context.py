"""Schema context mirrors the view registry exactly."""

from __future__ import annotations

from dashboard.ask.schema_context import build_schema_context
from dashboard.data import registry


def test_schema_context_matches_registry() -> None:
    rendered = build_schema_context()
    views = registry.load_views()

    rendered_views = {
        line.removeprefix("View: ")
        for line in rendered.splitlines()
        if line.startswith("View: ")
    }
    assert rendered_views == set(views)
    assert len(rendered_views) == len(views)

    for view_name, spec in views.items():
        block = rendered.split(f"View: {view_name}\n", 1)[1].split("\n\n", 1)[0]
        assert f"TTL seconds: {spec.ttl_seconds}" in block
        if spec.description:
            assert f"Description: {spec.description}" in block
        for column, column_type in spec.columns.items():
            assert f"- {column}: {column_type}" in block

        rendered_columns = {
            line.removeprefix("- ").split(": ", 1)[0]
            for line in block.splitlines()
            if line.startswith("- ")
        }
        assert rendered_columns == set(spec.columns)


def test_schema_context_has_no_extra_tables() -> None:
    rendered = build_schema_context()
    allowed = set(registry.load_views())
    rendered_views = {
        line.removeprefix("View: ")
        for line in rendered.splitlines()
        if line.startswith("View: ")
    }
    assert rendered_views <= allowed
    for forbidden in (
        "marts.",
        "silver.",
        "gold.",
        "bronze.",
        "pg_catalog.",
        "information_schema.",
    ):
        assert forbidden not in rendered
