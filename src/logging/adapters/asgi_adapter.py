"""ASGI middleware adapter for logging context.

This module provides middleware for ASGI frameworks (FastAPI, Starlette)
that automatically sets logging context for each request.

Usage with FastAPI:
    from fastapi import FastAPI
    from src.logging import setup_logging
    from src.logging.adapters.asgi_adapter import LoggingMiddleware

    setup_logging()

    app = FastAPI()
    app.add_middleware(LoggingMiddleware)

    @app.get("/")
    async def root():
        logger.info("Handling request")  # Includes correlation_id automatically
        return {"status": "ok"}

Usage with Starlette:
    from starlette.applications import Starlette
    from src.logging.adapters.asgi_adapter import LoggingMiddleware

    app = Starlette()
    app.add_middleware(LoggingMiddleware)
"""

import time
from collections.abc import Awaitable, Callable
from typing import Any, ClassVar
from uuid import uuid4

from src.logging.context import clear_context, set_correlation_id, set_extra_context
from src.logging.logger import get_logger

logger = get_logger(__name__)

# Type aliases for ASGI
ASGIScope = dict[str, Any]
ASGIReceive = Callable[[], Awaitable[dict[str, Any]]]
ASGISend = Callable[[dict[str, Any]], Awaitable[None]]
ASGIApp = Callable[[ASGIScope, ASGIReceive, ASGISend], Awaitable[None]]


class LoggingMiddleware:
    """ASGI middleware that sets logging context for each request.

    Features:
    - Extracts or generates correlation ID from request headers
    - Sets request metadata (method, path, client IP) in context
    - Logs request start and completion with timing
    - Clears context after request to prevent leakage

    Headers checked for correlation ID (in order):
    - X-Request-ID
    - X-Correlation-ID
    - X-Trace-ID

    If no header is present, generates a new UUID.
    """

    # Headers to check for correlation ID (in order of preference)
    CORRELATION_HEADERS: ClassVar[list[str]] = [
        "x-request-id",
        "x-correlation-id",
        "x-trace-id",
    ]

    def __init__(
        self,
        app: ASGIApp,
        *,
        log_requests: bool = True,
        log_responses: bool = True,
    ) -> None:
        """Initialize the middleware.

        Args:
            app: The ASGI application to wrap.
            log_requests: Whether to log incoming requests.
            log_responses: Whether to log response completion with timing.
        """
        self.app = app
        self.log_requests = log_requests
        self.log_responses = log_responses

    async def __call__(
        self,
        scope: ASGIScope,
        receive: ASGIReceive,
        send: ASGISend,
    ) -> None:
        """Handle ASGI request."""
        # Only process HTTP requests
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start_time = time.perf_counter()

        try:
            # Extract correlation ID from headers or generate new one
            corr_id = self.extract_correlation_id(scope)
            set_correlation_id(corr_id)

            # Set request context
            self.set_request_context(scope)

            # Log request
            if self.log_requests:
                logger.info(
                    f"{scope['method']} {scope['path']}",
                    extra={"event": "request_started"},
                )

            # Track response status
            response_status: int | None = None

            async def send_wrapper(message: dict[str, Any]) -> None:
                nonlocal response_status
                if message["type"] == "http.response.start":
                    response_status = message["status"]
                await send(message)

            # Process request
            await self.app(scope, receive, send_wrapper)

            # Log response
            if self.log_responses:
                duration_ms = (time.perf_counter() - start_time) * 1000
                logger.info(
                    f"{scope['method']} {scope['path']} completed",
                    extra={
                        "event": "request_completed",
                        "status_code": response_status,
                        "duration_ms": round(duration_ms, 2),
                    },
                )

        finally:
            # Always clear context to prevent leakage between requests
            clear_context()

    def extract_correlation_id(self, scope: ASGIScope) -> str:
        """Extract correlation ID from request headers or generate new one."""
        headers = dict(scope.get("headers", []))

        # Headers are bytes in ASGI
        for header_name in self.CORRELATION_HEADERS:
            header_bytes = header_name.encode("latin-1")
            if header_bytes in headers:
                return headers[header_bytes].decode("latin-1")

        # Generate new correlation ID if not found
        return str(uuid4())

    def set_request_context(self, scope: ASGIScope) -> None:
        """Set request metadata in logging context."""
        context: dict[str, Any] = {
            "http_method": scope.get("method", ""),
            "path": scope.get("path", ""),
        }

        # Client IP (check for X-Forwarded-For for proxied requests)
        headers = dict(scope.get("headers", []))
        forwarded_for = headers.get(b"x-forwarded-for")
        if forwarded_for:
            # X-Forwarded-For may contain multiple IPs, take the first
            context["client_ip"] = forwarded_for.decode("latin-1").split(",")[0].strip()
        elif scope.get("client"):
            context["client_ip"] = scope["client"][0]

        # Query string
        if query_string := scope.get("query_string"):
            context["query_string"] = query_string.decode("latin-1")

        set_extra_context(**context)


def create_logging_middleware(
    *,
    log_requests: bool = True,
    log_responses: bool = True,
) -> type[LoggingMiddleware]:
    """Create configured LoggingMiddleware class.

    Use this when you need to pass configuration to the middleware
    but your framework requires a class (not an instance).

    Args:
        log_requests: Whether to log incoming requests.
        log_responses: Whether to log response completion.

    Returns:
        A configured LoggingMiddleware class.

    Example:
        app.add_middleware(create_logging_middleware(log_requests=False))
    """

    class ConfiguredLoggingMiddleware(LoggingMiddleware):
        def __init__(self, app: ASGIApp) -> None:
            super().__init__(
                app,
                log_requests=log_requests,
                log_responses=log_responses,
            )

    return ConfiguredLoggingMiddleware
