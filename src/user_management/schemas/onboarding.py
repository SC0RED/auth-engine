"""Onboarding request and response schemas.

Pydantic models for multi-step tenant provisioning.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class OnboardingRequest(BaseModel):
    """Request schema for onboarding a new tenant."""

    # Organization fields
    organization_name: str = Field(min_length=1, max_length=255)
    organization_type_id: UUID
    tenant_type: str = Field(min_length=1, max_length=50)
    subscription_tier: str = Field(min_length=1, max_length=50)
    contract_start: date | None = None
    contract_end: date | None = None

    # Facility fields
    facility_name: str = Field(min_length=1, max_length=255)
    facility_type: str = Field(min_length=1, max_length=100)
    address_line_1: str = Field(min_length=1, max_length=255)
    address_line_2: str | None = None
    city: str = Field(min_length=1, max_length=100)
    state_province: str = Field(min_length=1, max_length=100)
    postal_code: str = Field(min_length=1, max_length=20)
    country: str = Field(default="US", min_length=2, max_length=2)

    # Admin user fields
    admin_email: EmailStr
    admin_name: str = Field(min_length=1, max_length=255)
    admin_username: str = Field(min_length=1, max_length=255)

    # Optional
    settings: dict[str, str | int | float | bool | None] | None = None


class OnboardingResponse(BaseModel):
    """Response schema for onboarding result."""

    organization_id: UUID
    facility_id: UUID
    admin_user_id: UUID
    admin_role_id: UUID
    viewer_role_id: UUID
