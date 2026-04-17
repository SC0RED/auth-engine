"""Shared dependencies for internal API routes.

Common dependency functions used across multiple internal admin routers to
enforce internal access control.
"""

from __future__ import annotations

from src.auth.models import UserClaims
from src.exceptions import AuthorizationError


def validate_internal_user(user: UserClaims) -> None:
    """Validate user is an internal user."""
    if not user.is_internal:
        raise AuthorizationError("Internal access required")
