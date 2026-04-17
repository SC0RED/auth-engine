"""Application exception hierarchy.

This module provides a structured exception hierarchy for consistent
error handling across the application.

Architecture:
    AppError (base)
    ├── ClientError (4xx)
    │   ├── ValidationError (400)
    │   ├── BadRequestError (400)
    │   ├── AuthenticationError (401)
    │   ├── AuthorizationError (403)
    │   ├── NotFoundError (404)
    │   ├── ConflictError (409)
    │   └── RateLimitError (429)
    └── ServerError (5xx)
        ├── ProcessingError (500)
        ├── DatabaseError (500)
        ├── ConfigurationError (500)
        ├── ExternalServiceError (502)
        ├── ServiceUnavailableError (503)
        └── TimeoutError (504)

Usage:
    from src.exceptions import ValidationError, NotFoundError

    def get_user(user_id: str) -> User:
        user = repository.get(user_id)
        if user is None:
            raise NotFoundError(
                f"User {user_id} not found",
                resource_type="User",
                resource_id=user_id,
            )
        return user

Handler Usage:
    from src.exceptions import AppError, create_error_response, create_exception_handler

    # Option 1: Manual try/except
    try:
        result = process(data)
    except AppError as e:
        return create_error_response(e)

    # Option 2: Decorator
    @create_exception_handler
    def handler(event, context):
        return process(event)
"""

# Base exception
from src.exceptions.base import AppError

# Client errors (4xx)
from src.exceptions.client_errors import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    ClientError,
    ConflictError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)

# Handler utilities
from src.exceptions.handlers import (
    convert_integrity_error,
    create_error_response,
    create_exception_handler,
    create_success_response,
    get_constraint_name,
    get_http_status_for_error_code,
)

# Server errors (5xx)
from src.exceptions.server_errors import (
    ConfigurationError,
    DatabaseError,
    ExternalServiceError,
    ProcessingError,
    ServerError,
    ServiceUnavailableError,
    TimeoutError,
)

__all__ = [
    "AuthenticationError",
    "AuthorizationError",
    "BadRequestError",
    "ClientError",
    "ConfigurationError",
    "ConflictError",
    "DatabaseError",
    "ExternalServiceError",
    "NotFoundError",
    "ProcessingError",
    "RateLimitError",
    "ServerError",
    "ServiceUnavailableError",
    "AppError",
    "TimeoutError",
    "ValidationError",
    "convert_integrity_error",
    "create_error_response",
    "create_exception_handler",
    "create_success_response",
    "get_constraint_name",
    "get_http_status_for_error_code",
]
