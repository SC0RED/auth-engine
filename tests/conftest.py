"""Root test configuration.

Ensures test ordering: unit -> e2e to prevent module-level side
effects (e.g., importing src.main triggers setup_logging) from
affecting unit test expectations, and to run E2E tests (which
require AWS credentials) last.
"""

from __future__ import annotations

import pytest


def _reorder_tests(items: list[pytest.Item]) -> None:
    """Reorder tests so unit runs first, then e2e."""
    unit_tests: list[pytest.Item] = []
    e2e_tests: list[pytest.Item] = []
    other_tests: list[pytest.Item] = []

    for item in items:
        path = str(item.fspath)
        if "/e2e/" in path:
            e2e_tests.append(item)
        elif "/unit/" in path:
            unit_tests.append(item)
        else:
            other_tests.append(item)

    items[:] = other_tests + unit_tests + e2e_tests


pytest_collection_modifyitems = _reorder_tests
