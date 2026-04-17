"""Screen schemas for read-only master data endpoints.

Screens are defined via migrations and cannot be modified through the API.
Used by frontend to render permission checkbox grids.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ActionResponse(BaseModel):
    """Action response (view, create, edit, delete)."""

    code: str
    name: str
    description: str | None

    class Config:
        """Pydantic config."""

        from_attributes = True


class ScreenResponse(BaseModel):
    """Screen response with available actions."""

    id: UUID
    code: str
    name: str
    module: str
    description: str | None
    is_internal: bool
    is_active: bool
    display_order: int
    created_at: datetime
    updated_at: datetime

    class Config:
        """Pydantic config."""

        from_attributes = True


class ScreenListResponse(BaseModel):
    """Screen list response."""

    items: list[ScreenResponse]
    total: int
