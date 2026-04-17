"""Organization model for multi-tenant system."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy_utils import Ltree, LtreeType

from src.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.user_management.models.audit_log import AuditLog
    from src.user_management.models.facility import Facility
    from src.user_management.models.organization_relationship import OrganizationRelationship
    from src.user_management.models.organization_type import OrganizationType
    from src.user_management.models.role import Role
    from src.user_management.models.user import User


class Organization(TimestampMixin, Base):
    """Organization (tenant) model.

    The tenant entity — the billing, contractual, and governance boundary.
    Each organization has its own users, roles, and data isolated via RLS.

    Attributes:
        id: Unique identifier (used for RLS tenant context).
        name: Display name (e.g., "Wellstar Health System").
        organization_type_id: Entity type reference.
        tenant_type: SINGLE_FACILITY or MULTI_FACILITY.
        parent_id: Self-referencing parent. NULL = root/standalone.
        path: Materialized hierarchy path (e.g., root.org_5.org_12).
        depth: Tree depth. 0 = root.
        status: active, suspended, churned.
        is_active: Quick-check filter, kept in sync with status.
        allow_platform_admin_access: Opt-in consent for App admin access.
        can_manage_child_roles: Parent governance flag (on child record).
        can_manage_child_users: Parent governance flag (on child record).
        can_view_child_dashboard: Parent governance flag (on child record).
        can_receive_child_alerts: Parent governance flag (on child record).
        settings: Tenant-level config (JSONB).
        subscription_tier: DESIGN_PARTNER, STARTER, PROFESSIONAL, ENTERPRISE.
        contract_start: Contract start date.
        contract_end: Contract expiry date.
        billing_contact_email: Finance/billing email.
        primary_contact_email: Primary contact, used for default admin creation.
        onboarded_by: Internal user who performed onboarding.
        onboarded_at: When the organization was onboarded.
        organization_type: Related organization type.
        parent: Parent organization.
        children: Child organizations.
        users: Users in this organization.
        roles: Roles defined for this organization.
        facilities: Facilities owned by this organization.
        audit_logs: Audit logs for this organization.
        peer_relationships: Peer relationships (many-to-many).
        onboarding_user: Internal user who onboarded this org.
    """

    __tablename__ = "organizations"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    organization_type_id: Mapped[UUID] = mapped_column(
        ForeignKey("organization_types.id"),
        nullable=False,
    )
    tenant_type: Mapped[str] = mapped_column(String(50), nullable=False)
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("organizations.id"))
    path: Mapped[Ltree] = mapped_column(LtreeType, nullable=False)
    depth: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    allow_platform_admin_access: Mapped[bool] = mapped_column(default=False, nullable=False)
    can_manage_child_roles: Mapped[bool | None] = mapped_column()
    can_manage_child_users: Mapped[bool | None] = mapped_column()
    can_view_child_dashboard: Mapped[bool | None] = mapped_column()
    can_receive_child_alerts: Mapped[bool | None] = mapped_column()
    settings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    subscription_tier: Mapped[str] = mapped_column(String(50), nullable=False)
    contract_start: Mapped[date | None] = mapped_column(Date)
    contract_end: Mapped[date | None] = mapped_column(Date)
    billing_contact_email: Mapped[str | None] = mapped_column(String(255))
    primary_contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    onboarded_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Relationships
    organization_type: Mapped[OrganizationType] = relationship(
        back_populates="organizations",
        lazy="selectin",
    )
    parent: Mapped[Organization | None] = relationship(
        remote_side=[id],
        back_populates="children",
        lazy="selectin",
    )
    children: Mapped[list[Organization]] = relationship(
        back_populates="parent",
        lazy="selectin",
    )
    users: Mapped[list[User]] = relationship(
        back_populates="organization",
        foreign_keys="User.organization_id",
        lazy="selectin",
    )
    roles: Mapped[list[Role]] = relationship(
        back_populates="organization",
        lazy="selectin",
    )
    facilities: Mapped[list[Facility]] = relationship(
        back_populates="organization",
        lazy="selectin",
    )
    audit_logs: Mapped[list[AuditLog]] = relationship(
        back_populates="organization",
        lazy="selectin",
    )
    peer_relationships: Mapped[list[OrganizationRelationship]] = relationship(
        foreign_keys="OrganizationRelationship.organization_id",
        back_populates="organization",
        lazy="selectin",
    )
    onboarding_user: Mapped[User | None] = relationship(
        foreign_keys=[onboarded_by],
        lazy="selectin",
    )
