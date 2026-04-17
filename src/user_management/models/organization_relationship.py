"""OrganizationRelationship model for hierarchical organization structures."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.user_management.models.organization import Organization


class OrganizationRelationship(TimestampMixin, Base):
    """Many-to-many peer relationships between organizations.

    Stored as bidirectional pairs (e.g., vendor ↔ hospital).
    Parent-child hierarchy is handled by parent_id in organizations table.

    Attributes:
        id: Unique identifier.
        organization_id: One side of the relationship.
        related_organization_id: Other side of the relationship.
        relationship_type: Type code (e.g., supplies_to, supplied_by, partners_with).
        status: active or inactive.
        is_active: Quick-check filter, kept in sync with status.
        organization: Related organization.
        related_organization: Related organization (other side).
    """

    __tablename__ = "organization_relationships"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id"),
        nullable=False,
    )
    related_organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id"),
        nullable=False,
    )
    relationship_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    # Relationships
    organization: Mapped[Organization] = relationship(
        foreign_keys=[organization_id],
        back_populates="peer_relationships",
        lazy="selectin",
    )
    related_organization: Mapped[Organization] = relationship(
        foreign_keys=[related_organization_id],
        lazy="selectin",
    )
