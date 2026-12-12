"""Render allowlisted dashboard views as LLM schema context."""

from __future__ import annotations

from dashboard.data import registry


def build_schema_context() -> str:
    """Return exact registry schemas, types, columns, TTLs and descriptions."""
    views = registry.load_views()
    blocks: list[str] = []
    for view_name in sorted(views):
        spec = views[view_name]
        lines = [
            f"View: {view_name}",
            f"TTL seconds: {spec.ttl_seconds}",
        ]
        if spec.description:
            lines.append(f"Description: {spec.description}")
        lines.append("Columns:")
        lines.extend(
            f"- {column}: {column_type}" for column, column_type in spec.columns.items()
        )
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
