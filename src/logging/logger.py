"""Core logging configuration and logger factory.

This module provides the main API for configuring logging and obtaining logger instances.
It automatically selects the appropriate formatter based on configuration.

Usage:
    from src.logging import setup_logging, get_logger

    # Configure once at startup (module level for Lambda, app startup for servers)
    setup_logging()

    # Get logger instances wherever needed
    logger = get_logger(__name__)
    logger.info("Hello world")

Configuration via environment variables:
    LOG_LEVEL=INFO      # DEBUG, INFO, WARNING, ERROR, CRITICAL
    LOG_FORMAT=json     # json (production) or human (development)
    SERVICE_NAME=myapp  # Service identifier for log aggregation
"""

import logging
import sys
from dataclasses import dataclass, field
from typing import TextIO

from src.logging.config import LogFormat, LoggingConfig, get_logging_config
from src.logging.formatters import HumanFormatter, JSONFormatter


@dataclass
class LoggingState:
    """Internal state for logging configuration."""

    configured: bool = field(default=False)


# Module-level state container (avoids global statement)
_state = LoggingState()


def setup_logging(
    config: LoggingConfig | None = None,
    stream: TextIO | None = None,
    *,
    force: bool = False,
) -> None:
    """Set up the root logger with appropriate formatter and handler.

    This function should be called once at application startup:
    - For Lambda: At module level (runs on cold start)
    - For servers: In application factory or main entry point

    Args:
        config: Optional LoggingConfig instance. If not provided, loads from environment.
        stream: Output stream for logs. Defaults to sys.stdout.
        force: If True, reconfigure even if already configured. Useful for testing.

    Example:
        # Using environment variables (recommended)
        setup_logging()

        # With explicit config
        from src.logging import LoggingConfig
        config = LoggingConfig(log_level="DEBUG", log_format="human")
        setup_logging(config=config)
    """
    if _state.configured and not force:
        return

    # Load config from environment if not provided
    if config is None:
        config = get_logging_config()

    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(config.log_level.value)

    # Remove existing handlers to avoid duplicates
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Create handler with appropriate formatter
    handler = logging.StreamHandler(stream or sys.stdout)

    if config.log_format == LogFormat.JSON:
        formatter = JSONFormatter(
            service_name=config.service_name,
            include_timestamp=config.include_timestamp,
            include_location=config.include_location,
        )
    else:
        formatter = HumanFormatter(use_colors=True)

    handler.setFormatter(formatter)
    root_logger.addHandler(handler)

    # Reduce noise from third-party libraries
    logging.getLogger("boto3").setLevel(logging.WARNING)
    logging.getLogger("botocore").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    _state.configured = True


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance with the given name.

    Args:
        name: Logger name, typically __name__ of the calling module.

    Returns:
        A configured logger instance.

    Example:
        logger = get_logger(__name__)
        logger.info("Processing started")
        logger.error("Something failed", exc_info=True)
    """
    return logging.getLogger(name)


def reset_logging() -> None:
    """Reset logging configuration. Primarily for testing.

    This clears the configured state and removes all handlers from the root logger.
    """
    _state.configured = False

    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Clear the cached config
    get_logging_config.cache_clear()
