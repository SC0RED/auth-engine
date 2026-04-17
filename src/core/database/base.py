"""SQLAlchemy declarative base and shared mixins.

Provides the base class for all ORM models and reusable mixins for
common column patterns.

Design Patterns:
    - Template Method: Base defines structure, mixins add behavior
      (same pattern as src/exceptions/base.py)

Usage:
    from src.core.database.base import Base, SoftDeleteMixin, TimestampMixin

    class User(SoftDeleteMixin, TimestampMixin, Base):
        __tablename__ = "users"

        id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
        email: Mapped[str] = mapped_column(String(255))
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


class TimestampMixin:
    """Mixin that adds created_at and updated_at columns.

    Both columns use server-side defaults for consistency:
    - created_at: Set once on INSERT via server_default
    - updated_at: Set on INSERT and updated on every UPDATE via onupdate

    Attributes:
        created_at: Timestamp when the record was created.
        updated_at: Timestamp when the record was last updated.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class SoftDeleteMixin:
    """Mixin that adds soft delete support with dual-field pattern.

    Dual-field design:
    - status: Human-readable state for queries and display
    - is_active: Boolean flag for simple filtering

    Both fields must stay in sync. Use deactivate() to ensure consistency.

    Attributes:
        status: Human-readable status (e.g., "active", "suspended", "churned").
        is_active: Boolean flag for active/inactive filtering.
    """

    status: Mapped[str] = mapped_column(
        String(50),
        default="active",
        server_default="active",
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )

    def deactivate(self, *, status: str = "deactivated") -> None:
        """Mark the record as inactive.

        Keeps status and is_active in sync per the dual-field pattern.

        Args:
            status: The status to set (e.g., "deactivated", "suspended", "churned").
        """
        self.status = status
        self.is_active = False

    def reactivate(self) -> None:
        """Mark the record as active again.

        Restores both status and is_active to their active state.
        """
        self.status = "active"
        self.is_active = True
