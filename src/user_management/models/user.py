"""User model for authentication and authorization."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.user_management.models.audit_log import AuditLog
    from src.user_management.models.organization import Organization
    from src.user_management.models.role import Role


class User(TimestampMixin, Base):
    """User model for authentication and authorization.

    Individual user accounts. Every user belongs to one organization
    (or none for internal users).

    Attributes:
        id: Unique identifier.
        username: Login identifier (platform-wide unique).
        email: Email (platform-wide unique).
        cognito_sub: AWS Cognito user identifier (immutable link).
        authentication_provider: native, saml, or oidc.
        name: Display name.
        title: Job title.
        organization_id: Owning org. NULL for internal users.
        role_id: Assigned role.
        facility_access: Array of accessible facility IDs.
        notification_preferences: Per-severity notification config (JSONB).
        status: invited, active, deactivated.
        is_active: true only when status = 'active'.
        is_internal: true = internal platform admin.
        force_password_change: true = must change password on next login.
        invitation_token: Signed JWT for invitation flow.
        invitation_expires_at: Token expiry.
        is_default_admin: true = auto-created onboarding admin.
        last_login_at: Most recent successful login.
        created_by: User who created this account.
        organization: Related organization.
        role: Related role.
        audit_logs: Audit logs where user acted.
        created_users: Users created by this user.
        creator: User who created this user.
    """

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    cognito_sub: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    authentication_provider: Mapped[str] = mapped_column(
        String(50), default="native", nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str | None] = mapped_column(String(255))
    organization_id: Mapped[UUID | None] = mapped_column(ForeignKey("organizations.id"))
    role_id: Mapped[UUID | None] = mapped_column(ForeignKey("roles.id"), nullable=True)
    facility_access: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    notification_preferences: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)
    is_active: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_internal: Mapped[bool] = mapped_column(default=False, nullable=False)
    force_password_change: Mapped[bool] = mapped_column(default=False, nullable=False)
    invitation_token: Mapped[str | None] = mapped_column(Text)
    invitation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_default_admin: Mapped[bool] = mapped_column(default=False, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))

    # Local auth provider fields (only used when AUTH_PROVIDER=local)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    mfa_secret: Mapped[str | None] = mapped_column(String(255))

    # Relationships
    organization: Mapped[Organization | None] = relationship(
        back_populates="users",
        foreign_keys=[organization_id],
        lazy="selectin",
    )
    role: Mapped[Role | None] = relationship(
        foreign_keys=[role_id],
        back_populates="users",
        lazy="selectin",
    )
    audit_logs: Mapped[list[AuditLog]] = relationship(
        back_populates="user",
        lazy="selectin",
    )
    created_users: Mapped[list[User]] = relationship(
        back_populates="creator",
        foreign_keys=[created_by],
        lazy="selectin",
    )
    creator: Mapped[User | None] = relationship(
        remote_side=[id],
        back_populates="created_users",
        foreign_keys=[created_by],
        lazy="selectin",
    )

    @property
    def has_all_facility_access(self) -> bool:
        """Whether user has access to all facilities (TENANT_ADMIN role)."""
        return self.role is not None and self.role.name == "TENANT_ADMIN"
