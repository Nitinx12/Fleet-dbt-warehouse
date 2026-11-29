"""Mark every dashboard test as unit; imports resolve via repo-root pythonpath."""

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Dashboard tests are fast and isolated by construction."""
    for item in items:
        if "dashboard" in item.path.parts and item.get_closest_marker("unit") is None:
            item.add_marker(pytest.mark.unit)
