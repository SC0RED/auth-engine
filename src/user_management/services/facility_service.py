"""Facility business logic service.

CRUD operations and geocoding via AWS Location Service.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.core.events.publisher import publish_event
from src.core.utils.pagination import paginate_query
from src.exceptions import NotFoundError, ValidationError
from src.logging import get_logger
from src.user_management.error_codes import FACILITY_LAST_ACTIVE
from src.user_management.events import catalog
from src.user_management.models.facility import Facility
from src.user_management.models.organization import Organization
from src.user_management.schemas.facility import FacilityCreate, FacilityUpdate

logger = get_logger(__name__)


@dataclass
class GeocodingResult:
    """Result from geocoding an address."""

    latitude: Decimal
    longitude: Decimal
    county: str | None = None


class FacilityService:
    """Service for facility CRUD and geocoding."""

    def __init__(
        self,
        session: AsyncSession,
        location_client: Any = None,  # boto3 Location Service client (no type stubs)
    ) -> None:
        self.session = session
        self._location_client = location_client

    async def create_facility(self, data: FacilityCreate) -> Facility:
        """Create a new facility with optional geocoding.

        Geocoding failure does NOT fail facility creation. Sets
        is_geocoded=False and logs a warning.

        Args:
            data: Facility creation data.

        Returns:
            The created facility.

        Raises:
            NotFoundError: If organization does not exist.
        """
        await self._validate_organization_exists(data.organization_id)
        facility = Facility(
            name=data.name,
            organization_id=data.organization_id,
            facility_type=data.facility_type,
            address_line_1=data.address_line_1,
            address_line_2=data.address_line_2,
            city=data.city,
            state_province=data.state_province,
            postal_code=data.postal_code,
            country=data.country,
            timezone=data.timezone,
            attributes=data.attributes,
            status="active",
            is_active=True,
            is_geocoded=False,
        )
        self.session.add(facility)
        await self.session.flush()

        geo_result = await self._geocode_address(facility)
        if geo_result is not None:
            facility.latitude = geo_result.latitude
            facility.longitude = geo_result.longitude
            facility.county = geo_result.county
            facility.is_geocoded = True
            await self.session.flush()

        publish_event(
            catalog.FACILITY_CREATED,
            {
                "facility_id": str(facility.id),
                "organization_id": str(facility.organization_id),
                "name": facility.name,
                "facility_type": facility.facility_type,
                "status": facility.status,
            },
        )

        logger.info(
            "Facility created",
            extra={
                "facility_id": str(facility.id),
                "organization_id": str(facility.organization_id),
                "is_geocoded": facility.is_geocoded,
            },
        )
        return facility

    async def get_facility(
        self,
        facility_id: UUID,
        organization_id: UUID | None = None,
    ) -> Facility:
        """Get a facility by ID.

        Args:
            facility_id: The facility UUID.
            organization_id: When set, enforce the facility belongs to this org.

        Returns:
            The facility.

        Raises:
            NotFoundError: If not found.
        """
        query = select(Facility).where(Facility.id == facility_id)
        if organization_id is not None:
            query = query.where(Facility.organization_id == organization_id)

        result = await self.session.execute(query)
        facility = result.scalar_one_or_none()
        if facility is None:
            raise NotFoundError(
                message=f"Facility {facility_id} not found",
                resource_type="Facility",
                resource_id=str(facility_id),
            )
        return facility

    async def update_facility(
        self,
        facility_id: UUID,
        data: FacilityUpdate,
        organization_id: UUID | None = None,
    ) -> Facility:
        """Update a facility. Re-geocodes if address fields change.

        Args:
            facility_id: The facility UUID.
            data: Fields to update.
            organization_id: Optional org scope for RLS filtering.

        Returns:
            The updated facility.
        """
        facility = await self.get_facility(facility_id, organization_id=organization_id)

        update_data = data.model_dump(exclude_unset=True)
        address_fields = {
            "address_line_1",
            "address_line_2",
            "city",
            "state_province",
            "postal_code",
            "country",
        }
        address_changed = bool(address_fields & update_data.keys())

        for field, value in update_data.items():
            setattr(facility, field, value)

        if address_changed:
            geo_result = await self._geocode_address(facility)
            if geo_result is not None:
                facility.latitude = geo_result.latitude
                facility.longitude = geo_result.longitude
                facility.county = geo_result.county
                facility.is_geocoded = True
            else:
                facility.latitude = None
                facility.longitude = None
                facility.county = None
                facility.is_geocoded = False

        await self.session.flush()

        publish_event(
            catalog.FACILITY_UPDATED,
            {
                "facility_id": str(facility.id),
                "organization_id": str(facility.organization_id),
                "updated_fields": list(update_data.keys()),
            },
        )

        logger.info(
            "Facility updated",
            extra={"facility_id": str(facility.id)},
        )
        return facility

    async def list_facilities(
        self,
        *,
        organization_id: UUID | None = None,
        page: int = 1,
        page_size: int = 20,
        status: str | None = None,
    ) -> tuple[list[Facility], int]:
        """List facilities with optional filtering and pagination.

        Args:
            organization_id: Filter by organization.
            page: Page number (1-indexed).
            page_size: Items per page.
            status: Filter by status.

        Returns:
            Tuple of (facilities, total_count).
        """
        query = select(Facility)
        if organization_id is not None:
            query = query.where(Facility.organization_id == organization_id)
        if status is not None:
            query = query.where(Facility.status == status)
        query = query.order_by(Facility.created_at.desc())

        return await paginate_query(self.session, query, page=page, page_size=page_size)

    async def deactivate_facility(
        self,
        facility_id: UUID,
        organization_id: UUID | None = None,
    ) -> Facility:
        """Deactivate a facility. Prevents deactivating the last active facility.

        Args:
            facility_id: The facility UUID.
            organization_id: Optional org scope for RLS filtering.

        Returns:
            The deactivated facility.

        Raises:
            ValidationError: If this is the last active facility.
        """
        facility = await self.get_facility(facility_id, organization_id=organization_id)

        result = await self.session.execute(
            select(func.count())
            .select_from(Facility)
            .where(
                Facility.organization_id == facility.organization_id,
                Facility.is_active.is_(True),
            )
        )
        active_count = result.scalar_one()
        if active_count <= 1:
            raise ValidationError(
                message="Cannot deactivate the last active facility",
                error_code=FACILITY_LAST_ACTIVE,
                context={
                    "facility_id": str(facility_id),
                    "organization_id": str(facility.organization_id),
                },
            )

        facility.status = "inactive"
        facility.is_active = False
        await self.session.flush()

        publish_event(
            catalog.FACILITY_DEACTIVATED,
            {
                "facility_id": str(facility.id),
                "organization_id": str(facility.organization_id),
                "status": facility.status,
            },
        )

        logger.info(
            "Facility deactivated",
            extra={"facility_id": str(facility.id)},
        )
        return facility

    async def _geocode_address(self, facility: Facility) -> GeocodingResult | None:
        """Geocode a facility address using AWS Location Service.

        Graceful degradation: returns None on failure instead of raising.

        Args:
            facility: Facility with address fields.

        Returns:
            GeocodingResult or None if geocoding failed or low confidence.
        """
        if self._location_client is None:
            return None

        address_text = self._build_address_text(facility)
        settings = get_settings()

        try:
            response = await asyncio.to_thread(
                self._location_client.search_place_index_for_text,
                IndexName=settings.geocode_place_index_name,
                Text=address_text,
                MaxResults=1,
            )
        except (BotoCoreError, ClientError, OSError) as error:
            logger.warning(
                "Geocoding failed",
                extra={
                    "facility_id": str(facility.id),
                    "error": str(error),
                },
            )
            return None

        results = response.get("Results", [])
        if not results:
            return None

        result = results[0]
        relevance = result.get("Relevance", 0)
        if relevance < settings.geocode_confidence_threshold:
            logger.info(
                "Geocoding result below confidence threshold",
                extra={
                    "facility_id": str(facility.id),
                    "relevance": relevance,
                    "threshold": settings.geocode_confidence_threshold,
                },
            )
            return None

        place = result.get("Place", {})
        point = place.get("Geometry", {}).get("Point", [])
        min_coordinate_count = 2
        if len(point) < min_coordinate_count:
            return None

        return GeocodingResult(
            latitude=Decimal(str(point[1])),
            longitude=Decimal(str(point[0])),
            county=place.get("SubRegion"),
        )

    async def _validate_organization_exists(self, organization_id: UUID) -> None:
        """Validate that an organization exists.

        Args:
            organization_id: Organization UUID to check.

        Raises:
            NotFoundError: If organization not found.
        """
        result = await self.session.execute(
            select(Organization).where(Organization.id == organization_id)
        )
        if result.scalar_one_or_none() is None:
            raise NotFoundError(
                f"Organization {organization_id} not found",
                resource_type="Organization",
                resource_id=str(organization_id),
            )

    def _build_address_text(self, facility: Facility) -> str:
        """Build a geocodable address string from facility fields.

        Args:
            facility: Facility with address fields.

        Returns:
            Address string for geocoding.
        """
        parts = [facility.address_line_1]
        if facility.address_line_2:
            parts.append(facility.address_line_2)
        parts.extend(
            [
                facility.city,
                facility.state_province,
                facility.postal_code,
                facility.country,
            ]
        )
        return ", ".join(parts)
