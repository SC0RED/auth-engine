"""Screen model for permission system."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.user_management.models.role_permission import RolePermission


class Screen(TimestampMixin, Base):
    """Screen/page model for permission system.

    Represents screens (pages/views) in the application that can have
    permissions assigned to them via roles. Master data seeded via migrations.

    Attributes:
        id: Unique identifier.
        code: Stable programmatic key (e.g., tenant_users).
        name: Display name for the permission grid.
        description: Tooltip text explaining the screen.
        module: Grouping label (e.g., "Administration", "Settings").
        is_internal: true = internal admin screen, false = tenant screen.
        is_active: Soft delete / feature-flag.
        display_order: Sort order in the permission grid.
        role_permissions: Permissions assigned to this screen.
    """

    __tablename__ = "screens"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    module: Mapped[str] = mapped_column(String(100), nullable=False)
    is_internal: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    display_order: Mapped[int] = mapped_column(nullable=False)

    # Relationships
    role_permissions: Mapped[list[RolePermission]] = relationship(
        back_populates="screen",
        lazy="selectin",
    )
