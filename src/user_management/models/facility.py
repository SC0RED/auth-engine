"""Facility model for physical locations."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.user_management.models.organization import Organization


class Facility(TimestampMixin, Base):
    """Facility model for physical locations within an organization.

    Represents physical sites or locations. The AI's context document
    for threat assessments.

    Attributes:
        id: Unique identifier.
        name: Facility name.
        organization_id: Owning tenant.
        facility_type: Dynamic type (e.g., acute_care, power_plant, k12_school).
        address_line_1: Street address.
        address_line_2: Suite, floor, building.
        city: City.
        county: County (auto-populated from geocoding).
        state_province: State/province code.
        postal_code: ZIP/postal code.
        country: ISO 3166-1 alpha-2 country code.
        latitude: Auto-geocoded latitude.
        longitude: Auto-geocoded longitude.
        is_geocoded: Whether coordinates have been derived from address.
        timezone: IANA timezone.
        status: Facility status (active, onboarding, inactive).
        is_active: Quick-check filter.
        attributes: Industry-specific operational metadata (JSONB).
        emitter_settings: Per-emitter visibility controls (JSONB).
        organization: Related organization.
    """

    __tablename__ = "facilities"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id"),
        nullable=False,
    )
    facility_type: Mapped[str] = mapped_column(String(100), nullable=False)
    address_line_1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line_2: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    county: Mapped[str | None] = mapped_column(String(100))
    state_province: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False)
    country: Mapped[str] = mapped_column(String(2), default="US", nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    is_geocoded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timezone: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    attributes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    emitter_settings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    # Relationships
    organization: Mapped[Organization] = relationship(
        back_populates="facilities",
        lazy="selectin",
    )
