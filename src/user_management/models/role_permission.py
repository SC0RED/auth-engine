"""RolePermission model for assigning permissions to roles."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.user_management.models.role import Role
    from src.user_management.models.screen import Screen


class RolePermission(TimestampMixin, Base):
    """Role permission model for RBAC.

    Screen + action permission entries per role. Replaced atomically
    when a role is updated.

    Attributes:
        id: Unique identifier.
        role_id: Parent role.
        screen_id: Target screen.
        can_view: View access.
        can_create: Create access.
        can_edit: Edit access.
        can_delete: Delete access.
        role: Related role.
        screen: Related screen.
    """

    __tablename__ = "role_permissions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    role_id: Mapped[UUID] = mapped_column(
        ForeignKey("roles.id"),
        nullable=False,
    )
    screen_id: Mapped[UUID] = mapped_column(
        ForeignKey("screens.id"),
        nullable=False,
    )
    can_view: Mapped[bool] = mapped_column(default=False, nullable=False)
    can_create: Mapped[bool] = mapped_column(default=False, nullable=False)
    can_edit: Mapped[bool] = mapped_column(default=False, nullable=False)
    can_delete: Mapped[bool] = mapped_column(default=False, nullable=False)

    # Relationships
    role: Mapped[Role] = relationship(
        back_populates="permissions",
        lazy="selectin",
    )
    screen: Mapped[Screen] = relationship(
        back_populates="role_permissions",
        lazy="selectin",
    )

    @property
    def screen_code(self) -> str:
        """Screen code for API serialization."""
        return self.screen.code
