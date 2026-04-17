"""Authentication module for Cognito integration."""

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims

__all__ = [
    "UserClaims",
    "get_current_user",
]
