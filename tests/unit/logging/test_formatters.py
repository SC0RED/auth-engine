"""Tests for logging formatters."""

import json
import logging
import sys

import pytest

from src.logging import (
    HumanFormatter,
    JSONFormatter,
    clear_context,
    set_correlation_id,
    set_extra_context,
)
from src.logging.logger import reset_logging


def generate_test_value_error() -> None:
    """Raise a ValueError for testing exception handling."""
    raise ValueError("Test error")


@pytest.fixture(autouse=True)
def reset_logging_state() -> None:
    """Reset logging state before each test."""
    reset_logging()
    clear_context()


class TestJSONFormatter:
    """Tests for JSONFormatter."""

    def test_formats_as_valid_json(self) -> None:
        """Test output is valid JSON."""
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)
        parsed = json.loads(output)

        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "test.logger"
        assert parsed["message"] == "Test message"

    def test_includes_correlation_id(self) -> None:
        """Test correlation ID is included when set."""
        set_correlation_id("corr-123")
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)
        parsed = json.loads(output)

        assert parsed["correlation_id"] == "corr-123"

    def test_includes_extra_context(self) -> None:
        """Test extra context is included in output."""
        set_extra_context(user_id="user-123")
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)
        parsed = json.loads(output)

        assert parsed["user_id"] == "user-123"

    def test_includes_service_name(self) -> None:
        """Test service name is included."""
        formatter = JSONFormatter(service_name="my-service")
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)
        parsed = json.loads(output)

        assert parsed["service"] == "my-service"

    def test_includes_location_info(self) -> None:
        """Test location info (module, function, line) is included."""
        formatter = JSONFormatter(include_location=True)
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test",
            args=(),
            exc_info=None,
        )
        record.funcName = "test_function"
        record.module = "test_module"

        output = formatter.format(record)
        parsed = json.loads(output)

        assert parsed["module"] == "test_module"
        assert parsed["function"] == "test_function"
        assert parsed["line"] == 42

    def test_excludes_location_when_disabled(self) -> None:
        """Test location info is excluded when disabled."""
        formatter = JSONFormatter(include_location=False)
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)
        parsed = json.loads(output)

        assert "module" not in parsed
        assert "function" not in parsed
        assert "line" not in parsed

    def test_includes_exception_info(self) -> None:
        """Test exception info is included when present."""
        formatter = JSONFormatter()

        try:
            generate_test_value_error()
        except ValueError:
            record = logging.LogRecord(
                name="test",
                level=logging.ERROR,
                pathname="test.py",
                lineno=1,
                msg="Error occurred",
                args=(),
                exc_info=sys.exc_info(),
            )

        output = formatter.format(record)
        parsed = json.loads(output)

        assert "exception" in parsed
        assert parsed["exception"]["type"] == "ValueError"
        assert "Test error" in parsed["exception"]["message"]


class TestHumanFormatter:
    """Tests for HumanFormatter."""

    def test_includes_all_parts(self) -> None:
        """Test human format includes timestamp, level, logger, message."""
        formatter = HumanFormatter(use_colors=False)
        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)

        assert "INFO" in output
        assert "test.logger" in output
        assert "Test message" in output

    def test_includes_correlation_id(self) -> None:
        """Test human format includes correlation ID when set."""
        set_correlation_id("human-corr-123")
        formatter = HumanFormatter(use_colors=False)
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)

        assert "correlation_id=human-corr-123" in output


class TestHumanFormatterAdvanced:
    """Advanced tests for HumanFormatter."""

    def test_truncates_long_logger_names(self) -> None:
        """Test logger names longer than 30 chars are truncated."""
        formatter = HumanFormatter(use_colors=False)
        record = logging.LogRecord(
            name="very.long.logger.name.that.exceeds.thirty.characters",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)

        # Should contain truncated name with ...
        assert "..." in output

    def test_includes_extra_context_fields(self) -> None:
        """Test human formatter includes extra context."""
        set_extra_context(tenant_id="tenant-123", region="us-east-1")
        formatter = HumanFormatter(use_colors=False)
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)

        assert "tenant_id=tenant-123" in output
        assert "region=us-east-1" in output

    def test_includes_record_extra_fields(self) -> None:
        """Test human formatter includes extra fields from record."""
        formatter = HumanFormatter(use_colors=False)
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )
        record.custom_field = "custom_value"

        output = formatter.format(record)

        assert "custom_field=custom_value" in output

    def test_includes_exception_traceback(self) -> None:
        """Test human formatter includes exception traceback."""

        formatter = HumanFormatter(use_colors=False)

        try:
            generate_test_value_error()
        except ValueError:
            record = logging.LogRecord(
                name="test",
                level=logging.ERROR,
                pathname="test.py",
                lineno=1,
                msg="Error",
                args=(),
                exc_info=sys.exc_info(),
            )

        output = formatter.format(record)

        assert "ValueError" in output
        assert "Test error" in output


class TestJSONFormatterAdvanced:
    """Advanced tests for JSONFormatter."""

    def test_excludes_timestamp_when_disabled(self) -> None:
        """Test timestamp can be excluded."""
        formatter = JSONFormatter(include_timestamp=False)
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)
        parsed = json.loads(output)

        assert "timestamp" not in parsed

    def test_includes_record_extra_fields(self) -> None:
        """Test JSON formatter includes extra fields from record."""
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test",
            args=(),
            exc_info=None,
        )
        record.request_id = "req-123"

        output = formatter.format(record)
        parsed = json.loads(output)

        assert parsed["request_id"] == "req-123"
