"""Role schemas for request validation and response serialization.

Handles custom role creation, permission assignment, and role management.
System roles (SUPER_ADMIN, TENANT_ADMIN, VIEWER) are read-only.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class RolePermissionPayload(BaseModel):
    """Permission assignment for a single screen."""

    screen_code: str
    can_view: bool = False
    can_create: bool = False
    can_edit: bool = False
    can_delete: bool = False


class RoleCreate(BaseModel):
    """Create custom role with permissions."""

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    permissions: list[RolePermissionPayload] = []


class RoleUpdate(BaseModel):
    """Update role name, description, or permissions."""

    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    permissions: list[RolePermissionPayload] | None = None


class RolePermissionResponse(BaseModel):
    """Role permission response."""

    id: UUID
    role_id: UUID
    screen_code: str
    can_view: bool
    can_create: bool
    can_edit: bool
    can_delete: bool

    class Config:
        """Pydantic config."""

        from_attributes = True


class RoleResponse(BaseModel):
    """Role response with permissions."""

    id: UUID
    name: str
    description: str | None
    organization_id: UUID | None
    is_system_role: bool
    is_internal: bool
    status: str
    is_active: bool
    permissions: list[RolePermissionResponse]
    created_at: datetime
    updated_at: datetime

    class Config:
        """Pydantic config."""

        from_attributes = True


class RoleListResponse(BaseModel):
    """Paginated role list response."""

    items: list[RoleResponse]
    total: int
    page: int
    page_size: int
