"""Facility request and response schemas.

Pydantic models for facility CRUD operations.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class FacilityCreate(BaseModel):
    """Request schema for creating a facility."""

    name: str = Field(min_length=1, max_length=255)
    organization_id: UUID
    facility_type: str = Field(min_length=1, max_length=100)
    address_line_1: str = Field(min_length=1, max_length=255)
    address_line_2: str | None = None
    city: str = Field(min_length=1, max_length=100)
    state_province: str = Field(min_length=1, max_length=100)
    postal_code: str = Field(min_length=1, max_length=20)
    country: str = Field(default="US", min_length=2, max_length=2)
    timezone: str | None = None
    attributes: dict[str, str | int | float | bool | None] | None = None


class FacilityUpdate(BaseModel):
    """Request schema for updating a facility."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    facility_type: str | None = None
    address_line_1: str | None = None
    address_line_2: str | None = None
    city: str | None = None
    state_province: str | None = None
    postal_code: str | None = None
    country: str | None = None
    timezone: str | None = None
    attributes: dict[str, str | int | float | bool | None] | None = None


class FacilityResponse(BaseModel):
    """Response schema for a facility."""

    model_config = {"from_attributes": True}

    id: UUID
    name: str
    organization_id: UUID
    facility_type: str
    address_line_1: str
    address_line_2: str | None = None
    city: str
    county: str | None = None
    state_province: str
    postal_code: str
    country: str
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    is_geocoded: bool
    timezone: str | None = None
    status: str
    is_active: bool
    attributes: dict[str, str | int | float | bool | None] | None = None
    created_at: datetime
    updated_at: datetime
