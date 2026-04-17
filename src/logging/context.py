"""Context variables for request-scoped logging data.

This module uses Python's contextvars to store request-scoped data that should
be included in every log message. This works correctly in both sync and async
code, and is thread-safe for concurrent requests.

Usage:
    from src.logging.context import set_correlation_id, set_extra_context

    # Set correlation ID (typically from request header or Lambda context)
    set_correlation_id("abc-123")

    # Set additional context that should appear in all logs
    set_extra_context(user_id="user-456", tenant_id="tenant-789")

    # Now all log messages will include these values
    logger.info("Processing")
    # Output: {"correlation_id": "abc-123", "user_id": "user-456", ...}
"""

from contextvars import ContextVar
from typing import Any
from uuid import uuid4

# Primary correlation ID for request tracing
correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")

# Additional context fields to include in every log message
_extra_context: ContextVar[dict[str, Any] | None] = ContextVar("extra_context", default=None)


def get_correlation_id() -> str:
    """Get the current correlation ID.

    Returns:
        The correlation ID for the current context, or empty string if not set.
    """
    return correlation_id.get()


def set_correlation_id(value: str) -> None:
    """Set the correlation ID for the current context.

    Args:
        value: The correlation ID (typically from request header or Lambda context)
    """
    correlation_id.set(value)


def generate_correlation_id() -> str:
    """Generate and set a new correlation ID.

    Returns:
        The generated correlation ID.
    """
    new_id = str(uuid4())
    correlation_id.set(new_id)
    return new_id


def get_extra_context() -> dict[str, Any]:
    """Get the current extra context.

    Returns:
        Dictionary of extra context fields.
    """
    context = _extra_context.get()
    if context is None:
        return {}
    return context.copy()


def set_extra_context(**kwargs: Any) -> None:
    """Set additional context fields to include in all log messages.

    Args:
        **kwargs: Key-value pairs to include in log messages.

    Example:
        set_extra_context(user_id="123", tenant_id="456")
    """
    current = _extra_context.get()
    current = {} if current is None else current.copy()
    current.update(kwargs)
    _extra_context.set(current)


def clear_context() -> None:
    """Clear all context (correlation ID and extra context).

    Call this at the end of request processing to prevent context leakage.
    Note: In Lambda, each invocation has a fresh context, so this is optional.
    For long-running servers, middleware should call this after each request.
    """
    correlation_id.set("")
    _extra_context.set(None)
