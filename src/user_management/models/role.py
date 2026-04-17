"""Role model for RBAC system."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.user_management.models.organization import Organization
    from src.user_management.models.role_permission import RolePermission
    from src.user_management.models.user import User


class Role(TimestampMixin, Base):
    """Role model for Role-Based Access Control (RBAC).

    Role definitions for RBAC. Includes fixed system roles and custom
    tenant-created roles.

    Attributes:
        id: Unique identifier.
        name: Role name, unique within its organization.
        description: Purpose description.
        organization_id: Owning org. NULL for internal roles.
        is_system_role: true = cannot be deleted/modified.
        is_internal: true = App internal role.
        status: active or inactive.
        is_active: Quick-check filter.
        created_by: Creator (NULL for system roles).
        organization: Related organization.
        users: Users assigned to this role.
        permissions: Permissions assigned to this role.
        creator: User who created this role.
    """

    __tablename__ = "roles"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    organization_id: Mapped[UUID | None] = mapped_column(ForeignKey("organizations.id"))
    is_system_role: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_internal: Mapped[bool] = mapped_column(default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))

    # Relationships
    organization: Mapped[Organization | None] = relationship(
        back_populates="roles",
        lazy="selectin",
    )
    users: Mapped[list[User]] = relationship(
        foreign_keys="User.role_id",
        back_populates="role",
        lazy="selectin",
    )
    permissions: Mapped[list[RolePermission]] = relationship(
        back_populates="role",
        lazy="selectin",
    )
    creator: Mapped[User | None] = relationship(
        foreign_keys=[created_by],
        lazy="selectin",
    )
