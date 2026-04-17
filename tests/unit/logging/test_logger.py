"""Tests for logging setup and get_logger functions."""

import json
import logging
from io import StringIO

import pytest

from src.logging import (
    LoggingConfig,
    clear_context,
    get_logger,
    set_correlation_id,
    set_extra_context,
    setup_logging,
)
from src.logging.config import LogFormat, LogLevel
from src.logging.logger import reset_logging


@pytest.fixture(autouse=True)
def reset_logging_state() -> None:
    """Reset logging state before each test."""
    reset_logging()
    clear_context()


class TestConfigureLogging:
    """Tests for setup_logging function."""

    def test_configures_root_logger(self) -> None:
        """Test setup_logging sets up root logger."""
        stream = StringIO()
        config = LoggingConfig(log_level=LogLevel.DEBUG, log_format=LogFormat.JSON)

        setup_logging(config=config, stream=stream)

        root_logger = logging.getLogger()
        assert root_logger.level == logging.DEBUG
        assert len(root_logger.handlers) == 1

    def test_only_configures_once(self) -> None:
        """Test logging is only configured once without force=True."""
        stream = StringIO()
        config = LoggingConfig(log_format=LogFormat.JSON)

        setup_logging(config=config, stream=stream)
        setup_logging(config=config, stream=stream)

        root_logger = logging.getLogger()
        assert len(root_logger.handlers) == 1

    def test_force_reconfigures(self) -> None:
        """Test force=True allows reconfiguration."""
        stream1 = StringIO()
        stream2 = StringIO()
        config = LoggingConfig(log_format=LogFormat.JSON)

        setup_logging(config=config, stream=stream1)
        setup_logging(config=config, stream=stream2, force=True)

        # Should have reconfigured with new stream
        root_logger = logging.getLogger()
        assert len(root_logger.handlers) == 1


class TestGetLogger:
    """Tests for get_logger function."""

    def test_returns_logger_with_name(self) -> None:
        """Test get_logger returns logger with correct name."""
        logger = get_logger("test.module")

        assert logger.name == "test.module"

    def test_same_name_returns_same_logger(self) -> None:
        """Test getting logger with same name returns same instance."""
        logger1 = get_logger("test.module")
        logger2 = get_logger("test.module")

        assert logger1 is logger2


class TestConfigureLoggingDefaults:
    """Tests for setup_logging with default behavior."""

    def test_configures_with_default_config(self) -> None:
        """Test setup_logging works without explicit config."""
        stream = StringIO()

        setup_logging(stream=stream)

        root_logger = logging.getLogger()
        assert len(root_logger.handlers) == 1


class TestIntegration:
    """Integration tests for logging module."""

    def test_full_logging_flow_json(self) -> None:
        """Test complete logging flow with JSON output."""
        stream = StringIO()
        config = LoggingConfig(
            log_level=LogLevel.INFO,
            log_format=LogFormat.JSON,
            service_name="test-service",
        )

        setup_logging(config=config, stream=stream)
        set_correlation_id("integration-test-123")
        set_extra_context(user_id="user-456")

        logger = get_logger("test.integration")
        logger.info("Integration test message")

        output = stream.getvalue()
        parsed = json.loads(output.strip())

        assert parsed["level"] == "INFO"
        assert parsed["message"] == "Integration test message"
        assert parsed["correlation_id"] == "integration-test-123"
        assert parsed["user_id"] == "user-456"
        assert parsed["service"] == "test-service"

    def test_full_logging_flow_human(self) -> None:
        """Test complete logging flow with human output."""
        stream = StringIO()
        config = LoggingConfig(
            log_level=LogLevel.INFO,
            log_format=LogFormat.HUMAN,
        )

        setup_logging(config=config, stream=stream)
        set_correlation_id("human-test-123")

        logger = get_logger("test.integration")
        logger.info("Human format test")

        output = stream.getvalue()

        assert "INFO" in output
        assert "Human format test" in output
        assert "correlation_id=human-test-123" in output
