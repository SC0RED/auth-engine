"""Flexible logging module for application services.

This module provides structured logging that works across deployment targets:
- AWS Lambda (logs to CloudWatch via stdout)
- ASGI servers (FastAPI, Starlette with uvicorn/gunicorn)
- Local development (human-readable output)

Usage:
    from src.logging import setup_logging, get_logger

    # Configure once at startup
    setup_logging()

    # Get logger instances
    logger = get_logger(__name__)
    logger.info("Processing request", extra={"user_id": "123"})

Environment Variables:
    LOG_LEVEL: DEBUG, INFO, WARNING, ERROR, CRITICAL (default: INFO)
    LOG_FORMAT: json, human (default: json)
    SERVICE_NAME: Service identifier for log aggregation

For Lambda:
    from src.logging.adapters.lambda_adapter import set_lambda_context
    set_lambda_context(event, context)

For FastAPI/ASGI:
    from src.logging.adapters.asgi_adapter import LoggingMiddleware
    app.add_middleware(LoggingMiddleware)
"""

from src.logging.config import LoggingConfig
from src.logging.context import (
    clear_context,
    correlation_id,
    get_correlation_id,
    get_extra_context,
    set_correlation_id,
    set_extra_context,
)
from src.logging.formatters import HumanFormatter, JSONFormatter
from src.logging.logger import get_logger, setup_logging

__all__ = [
    "HumanFormatter",
    "JSONFormatter",
    "LoggingConfig",
    "clear_context",
    "correlation_id",
    "get_correlation_id",
    "get_extra_context",
    "get_logger",
    "set_correlation_id",
    "set_extra_context",
    "setup_logging",
]
