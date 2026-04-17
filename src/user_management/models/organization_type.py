"""OrganizationType model for categorizing organizations."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.user_management.models.organization import Organization


class OrganizationType(TimestampMixin, Base):
    """Organization type lookup table.

    Defines the types of organizations in the system (e.g., Healthcare,
    Government, Emergency Services, etc.).

    Attributes:
        id: Unique identifier.
        name: Type name (e.g., "Healthcare Facility", "Government Agency").
        code: Short code for the type (e.g., "HEALTHCARE", "GOV").
        description: Detailed description of the organization type.
        is_active: Whether this type is currently active.
        organizations: Related organizations of this type.
    """

    __tablename__ = "organization_types"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    # Relationships
    organizations: Mapped[list[Organization]] = relationship(
        back_populates="organization_type",
        lazy="selectin",
    )
