"""Organization request and response schemas.

Pydantic models for organization CRUD and status management.
"""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class OrganizationCreate(BaseModel):
    """Request schema for creating an organization."""

    name: str = Field(min_length=1, max_length=255)
    organization_type_id: UUID
    tenant_type: str = Field(min_length=1, max_length=50)
    parent_id: UUID | None = None
    subscription_tier: str = Field(min_length=1, max_length=50)
    primary_contact_email: str = Field(min_length=1, max_length=255)
    billing_contact_email: str | None = None
    contract_start: date | None = None
    contract_end: date | None = None
    settings: dict[str, str | int | float | bool | None] | None = None


class OrganizationUpdate(BaseModel):
    """Request schema for updating an organization."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    billing_contact_email: str | None = None
    primary_contact_email: str | None = None
    subscription_tier: str | None = None
    contract_start: date | None = None
    contract_end: date | None = None
    settings: dict[str, str | int | float | bool | None] | None = None
    allow_platform_admin_access: bool | None = None


class OrganizationStatusUpdate(BaseModel):
    """Request schema for updating organization status."""

    status: str = Field(min_length=1, max_length=50)


class OrganizationResponse(BaseModel):
    """Response schema for an organization."""

    model_config = {"from_attributes": True}

    id: UUID
    name: str
    organization_type_id: UUID
    tenant_type: str
    parent_id: UUID | None = None
    path: str
    depth: int

    @field_validator("path", mode="before")
    @classmethod
    def coerce_path_to_string(cls, value: object) -> str:
        """Convert Ltree objects to plain strings for serialization."""
        return str(value)

    status: str
    is_active: bool
    allow_platform_admin_access: bool
    can_manage_child_roles: bool | None = None
    can_manage_child_users: bool | None = None
    can_view_child_dashboard: bool | None = None
    can_receive_child_alerts: bool | None = None
    settings: dict[str, str | int | float | bool | None] | None = None
    subscription_tier: str
    contract_start: date | None = None
    contract_end: date | None = None
    billing_contact_email: str | None = None
    primary_contact_email: str
    onboarded_by: UUID | None = None
    onboarded_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ManagementConfigResponse(BaseModel):
    """Response schema for organization management config."""

    model_config = {"from_attributes": True}

    organization_id: UUID
    can_manage_child_roles: bool | None = None
    can_manage_child_users: bool | None = None
    can_view_child_dashboard: bool | None = None
    can_receive_child_alerts: bool | None = None


class ManagementConfigUpdate(BaseModel):
    """Request schema for updating management config."""

    can_manage_child_roles: bool | None = None
    can_manage_child_users: bool | None = None
    can_view_child_dashboard: bool | None = None
    can_receive_child_alerts: bool | None = None
