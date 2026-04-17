"""AuditLog model for compliance and security monitoring."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.models.base import Base

if TYPE_CHECKING:
    from src.user_management.models.organization import Organization
    from src.user_management.models.user import User


class AuditLog(Base):
    """Audit log model for compliance and security monitoring.

    Immutable, append-only audit trail. Written exclusively by the
    Audit Lambda.

    Attributes:
        id: Unique identifier.
        timestamp: When the action occurred (UTC, microsecond precision).
        actor_type: USER, API_KEY, or SYSTEM.
        actor_id: Actor identifier. NULL for SYSTEM actions.
        actor_label: Human-readable actor name.
        organization_id: Tenant context. NULL for internal-only operations.
        action: CREATE, UPDATE, DELETE, LOGIN, LOGIN_FAILED, LOGOUT, etc.
        resource_type: Entity type affected (e.g., user, role, organization).
        resource_id: Specific entity ID.
        changes: What changed (old/new values for updates, full record for creates).
        ip_address: Request origin IP.
        user_agent: Browser/client identifier.
        request_id: Correlation ID for log tracing.
        organization: Related organization.
        user: Related user (actor).
    """

    __tablename__ = "audit_log"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(50), nullable=False)
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    actor_label: Mapped[str | None] = mapped_column(String(255))
    organization_id: Mapped[UUID | None] = mapped_column(ForeignKey("organizations.id"))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[UUID | None] = mapped_column()
    changes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(500))
    request_id: Mapped[UUID | None] = mapped_column()

    # Relationships
    organization: Mapped[Organization | None] = relationship(
        back_populates="audit_logs",
        lazy="selectin",
    )
    user: Mapped[User | None] = relationship(
        foreign_keys=[actor_id],
        back_populates="audit_logs",
        lazy="selectin",
    )
