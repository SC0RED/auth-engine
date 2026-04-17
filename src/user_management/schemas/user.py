"""User schemas for request validation and response serialization.

Handles user creation (direct and invitation modes), profile updates,
role assignment, and facility access management.
"""

from __future__ import annotations

import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

_USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.@+-]+$")
_USERNAME_ERROR = (
    "Username must contain only letters, numbers, dots, underscores, hyphens, "
    "plus signs, and @ (email-format usernames are allowed)"
)


def _validate_username_value(value: str) -> str:
    """Validate username allows alphanumeric, email-style, and common separators."""
    if not _USERNAME_PATTERN.match(value):
        raise ValueError(_USERNAME_ERROR)
    return value


class UserCreate(BaseModel):
    """Create user with direct password assignment (admin creates)."""

    email: EmailStr
    username: str = Field(min_length=3, max_length=255)
    name: str = Field(min_length=1, max_length=255)
    title: str | None = Field(None, max_length=255)
    role_id: UUID
    facility_access: list[UUID] = []
    password: str = Field(max_length=128)
    force_password_change: bool = True

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """Validate username format."""
        return _validate_username_value(value)


class UserInviteRequest(BaseModel):
    """Create user via invitation flow (user sets own password)."""

    email: EmailStr
    username: str = Field(min_length=3, max_length=255)
    name: str = Field(min_length=1, max_length=255)
    title: str | None = Field(None, max_length=255)
    role_id: UUID
    facility_access: list[UUID] = []

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """Validate username format."""
        return _validate_username_value(value)


class UserUpdate(BaseModel):
    """Update user profile (admin or self-service)."""

    name: str | None = Field(None, min_length=1, max_length=255)
    title: str | None = Field(None, max_length=255)
    email: str | None = None
    status: str | None = None


class UserRoleAssignment(BaseModel):
    """Assign role to user."""

    role_id: UUID


class UserFacilityAssignment(BaseModel):
    """Assign facility access to user."""

    facility_access: list[UUID]


class UserResponse(BaseModel):
    """User response with safe field exposure."""

    id: UUID
    email: str
    username: str
    name: str
    title: str | None
    organization_id: UUID | None
    role_id: UUID | None
    facility_access: list[UUID] | None
    has_all_facility_access: bool
    status: str
    is_active: bool
    is_internal: bool
    authentication_provider: str
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("facility_access", mode="before")
    @classmethod
    def coerce_facility_access_to_uuid(cls, value: list[str] | None) -> list[UUID] | None:
        """Coerce string facility IDs from DB ARRAY(String) to UUID."""
        if value is None:
            return None
        return [UUID(str(v)) if not isinstance(v, UUID) else v for v in value]


class UserListResponse(BaseModel):
    """Paginated user list response."""

    items: list[UserResponse]
    total: int
    page: int
    page_size: int
