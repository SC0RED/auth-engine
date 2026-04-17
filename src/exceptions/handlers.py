"""Exception handling utilities.

This module provides utilities for converting exceptions to API responses
following RFC 7807 (Problem Details for HTTP APIs).

Design Patterns:
- Strategy Pattern: Different response formats based on exception type
- Factory Method: Create structured error responses

Usage:
    from src.exceptions.handlers import create_error_response, exception_handler

    # In Lambda handler
    try:
        result = process_request(event)
        return create_success_response(200, result)
    except AppError as e:
        return create_error_response(e)

    # Or use the decorator
    @exception_handler
    def handler(event, context):
        return process_request(event)
"""

import json
from collections.abc import Callable
from functools import wraps
from http import HTTPStatus
from typing import Any, TypeGuard

from sqlalchemy.exc import IntegrityError

from src.core.exceptions.constraint_registry import ConstraintMapping, find_constraint
from src.exceptions.base import AppError

# Type alias for Lambda response
LambdaResponse = dict[str, Any]


def create_error_response(
    exception: AppError,
    *,
    include_context: bool = True,
    request_id: str | None = None,
) -> LambdaResponse:
    """Create an API Gateway error response from an exception.

    Follows RFC 7807 Problem Details format for error responses.

    Args:
        exception: The AppError to convert.
        include_context: Whether to include context in response (disable for production).
        request_id: Optional request ID for tracing.

    Returns:
        Lambda-compatible response dictionary.

    Example:
        >>> error = ValidationError("Invalid email", field="email")
        >>> response = create_error_response(error, request_id="req_123")
        >>> response["statusCode"]
        400
    """
    body: dict[str, Any] = {
        "type": f"https://errors.example.com/{exception.error_code}",
        "title": _format_error_title(exception.error_code),
        "status": exception.http_status,
        "detail": exception.message,
    }

    if request_id:
        body["instance"] = f"/requests/{request_id}"

    if include_context and exception.context:
        body["context"] = exception.context

    return {
        "statusCode": exception.http_status,
        "headers": {
            "Content-Type": "application/problem+json",
        },
        "body": json.dumps(body),
    }


def create_success_response(
    status_code: int,
    body: dict[str, Any],
) -> LambdaResponse:
    """Create an API Gateway success response.

    Args:
        status_code: HTTP status code (2xx).
        body: Response body dictionary.

    Returns:
        Lambda-compatible response dictionary.
    """
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
        },
        "body": json.dumps(body),
    }


def create_exception_handler[**P, T](
    func: Callable[P, T],
) -> Callable[P, T | LambdaResponse]:
    """Decorator that catches AppError and returns error responses.

    Use this decorator on Lambda handlers to automatically convert
    exceptions to proper API responses.

    Args:
        func: The handler function to wrap.

    Returns:
        Wrapped function that handles exceptions.

    Example:
        >>> @create_exception_handler
        ... def handler(event, context):
        ...     if not event.get("body"):
        ...         raise ValidationError("Missing request body")
        ...     return create_success_response(200, {"status": "ok"})
    """

    @wraps(func)
    def handle_call(*args: P.args, **kwargs: P.kwargs) -> T | LambdaResponse:
        try:
            return func(*args, **kwargs)
        except AppError as error:
            request_id = _extract_request_id(args)
            return create_error_response(error, request_id=request_id)
        except IntegrityError as error:
            request_id = _extract_request_id(args)
            mapped = convert_integrity_error(error)
            body: dict[str, Any] = {
                "type": f"https://errors.example.com/{mapped.error_code}",
                "title": _format_error_title(mapped.error_code),
                "status": mapped.http_status,
                "detail": mapped.message,
            }
            if request_id:
                body["instance"] = f"/requests/{request_id}"
            return {
                "statusCode": mapped.http_status,
                "headers": {"Content-Type": "application/problem+json"},
                "body": json.dumps(body),
            }

    return handle_call


def _format_error_title(error_code: str) -> str:
    """Format error code as human-readable title.

    Args:
        error_code: The error code (e.g., "VALIDATION_ERROR").

    Returns:
        Formatted title (e.g., "Validation Error").
    """
    return error_code.replace("_", " ").title()


def _is_string_dict(value: object) -> TypeGuard[dict[str, Any]]:
    """Type guard to check if value is a dict with string keys."""
    return isinstance(value, dict)


def _extract_request_id(args: tuple[object, ...]) -> str | None:
    """Extract request ID from Lambda event if present.

    Args:
        args: Function arguments (expecting event as first arg).

    Returns:
        Request ID if found, None otherwise.
    """
    if not args:
        return None

    event = args[0]
    if not _is_string_dict(event):
        return None

    # Try API Gateway request context
    request_context = event.get("requestContext")
    if not _is_string_dict(request_context):
        return None

    request_id = request_context.get("requestId")
    if isinstance(request_id, str):
        return request_id

    return None


def get_http_status_for_error_code(error_code: str) -> int:
    """Get HTTP status code for an error code.

    Uses the exception registry to look up the status code.

    Args:
        error_code: The error code to look up.

    Returns:
        HTTP status code, or 500 if not found.
    """
    exception_class = AppError.get_by_error_code(error_code)
    if exception_class is not None:
        return exception_class.http_status
    return HTTPStatus.INTERNAL_SERVER_ERROR


def get_constraint_name(exception: IntegrityError) -> str | None:
    """Extract the PostgreSQL constraint name from an IntegrityError.

    Supports both asyncpg (``constraint_name`` attribute) and psycopg2
    (``diag.constraint_name`` attribute) driver conventions.

    Args:
        exception: SQLAlchemy IntegrityError wrapping a database driver error.

    Returns:
        The constraint name, or None if it cannot be determined.
    """
    original = exception.orig
    if original is None:
        return None

    # asyncpg: attribute is directly on the exception
    constraint_name = getattr(original, "constraint_name", None)
    if isinstance(constraint_name, str):
        return constraint_name

    # psycopg2: attribute is on the diag object
    diagnostics = getattr(original, "diag", None)
    if diagnostics is not None:
        diag_constraint = getattr(diagnostics, "constraint_name", None)
        if isinstance(diag_constraint, str):
            return diag_constraint

    return None


def convert_integrity_error(exception: IntegrityError) -> ConstraintMapping:
    """Map an IntegrityError to a domain error code via the constraint registry.

    Extracts the constraint name from the database driver error and looks it up
    in the constraint registry. Returns the default CONFLICT mapping when the
    constraint name cannot be extracted or is not registered.

    Args:
        exception: SQLAlchemy IntegrityError.

    Returns:
        A ConstraintMapping with error_code, http_status, and message.
    """
    constraint_name = get_constraint_name(exception)
    if constraint_name is None:
        return find_constraint("")
    return find_constraint(constraint_name)
