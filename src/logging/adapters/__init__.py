"""Logging adapters for different deployment targets.

This package provides adapters that integrate the logging module with
specific deployment environments:

- lambda_adapter: For AWS Lambda functions
- asgi_adapter: For ASGI servers (FastAPI, Starlette)

Usage:
    # Lambda
    from src.logging.adapters.lambda_adapter import set_lambda_context

    # ASGI
    from src.logging.adapters.asgi_adapter import LoggingMiddleware
"""

from src.logging.adapters.asgi_adapter import LoggingMiddleware
from src.logging.adapters.lambda_adapter import set_lambda_context

__all__ = [
    "LoggingMiddleware",
    "set_lambda_context",
]
