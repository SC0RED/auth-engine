"""Tests for logging context (contextvars)."""

import pytest

from src.logging import (
    clear_context,
    get_correlation_id,
    get_extra_context,
    set_correlation_id,
    set_extra_context,
)
from src.logging.context import generate_correlation_id
from src.logging.logger import reset_logging


@pytest.fixture(autouse=True)
def reset_logging_state() -> None:
    """Reset logging state before each test."""
    reset_logging()
    clear_context()


class TestContext:
    """Tests for logging context (contextvars)."""

    def test_correlation_id_default_empty(self) -> None:
        """Test correlation ID is empty by default."""
        assert get_correlation_id() == ""

    def test_set_and_get_correlation_id(self) -> None:
        """Test setting and getting correlation ID."""
        set_correlation_id("test-correlation-123")

        assert get_correlation_id() == "test-correlation-123"

    def test_extra_context_default_empty(self) -> None:
        """Test extra context is empty by default."""
        assert get_extra_context() == {}

    def test_set_and_get_extra_context(self) -> None:
        """Test setting and getting extra context."""
        set_extra_context(user_id="user-123", tenant_id="tenant-456")

        context = get_extra_context()

        assert context["user_id"] == "user-123"
        assert context["tenant_id"] == "tenant-456"

    def test_extra_context_accumulates(self) -> None:
        """Test extra context accumulates across calls."""
        set_extra_context(field1="value1")
        set_extra_context(field2="value2")

        context = get_extra_context()

        assert context["field1"] == "value1"
        assert context["field2"] == "value2"

    def test_clear_context_clears_all(self) -> None:
        """Test clear_context clears correlation ID and extra context."""
        set_correlation_id("test-id")
        set_extra_context(field="value")

        clear_context()

        assert get_correlation_id() == ""
        assert get_extra_context() == {}


class TestGenerateCorrelationId:
    """Tests for generate_correlation_id function."""

    def test_generates_and_sets_uuid(self) -> None:
        """Test generate_correlation_id creates and sets a UUID."""

        result = generate_correlation_id()

        assert result != ""
        assert get_correlation_id() == result
        # UUID format: 8-4-4-4-12 hex chars
        parts = result.split("-")
        assert len(parts) == 5
