"""Audit log response schema for internal tenant data access."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AuditLogResponse(BaseModel):
    """Response schema for an audit log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    timestamp: datetime
    actor_type: str
    actor_id: UUID | None = None
    actor_label: str | None = None
    action: str
    resource_type: str
    resource_id: UUID | None = None
    changes: dict[str, object] | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    request_id: UUID | None = None
