"""Internal facility API endpoints.

CRUD endpoints for internal (App) users to manage facilities.
Router prefix is /facilities (main.py adds /internal/v1).
"""

from __future__ import annotations

from uuid import UUID

import boto3
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session
from src.core.middleware.permissions import check_requires_permission
from src.core.schemas.envelope import create_response
from src.core.schemas.pagination import PaginationMeta
from src.exceptions import AuthorizationError
from src.logging import get_logger
from src.user_management.schemas.facility import (
    FacilityCreate,
    FacilityResponse,
    FacilityUpdate,
)
from src.user_management.services.facility_service import FacilityService

logger = get_logger(__name__)

router = APIRouter(prefix="/facilities", tags=["internal-facilities"])


def _build_facility_service(session: AsyncSession) -> FacilityService:
    """Build FacilityService with session and location client for geocoding."""
    return FacilityService(session=session, location_client=boto3.client("location"))


def _require_internal(user: UserClaims) -> None:
    """Validate that the user is an internal user."""
    if not user.is_internal:
        raise AuthorizationError("Internal access required")


@router.post("")
async def handle_create_facility(
    body: FacilityCreate,
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "create"),
    ),
) -> dict[str, object]:
    """Create a facility (internal).

    Args:
        body: Facility creation data.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with created facility.
    """
    _require_internal(user)
    service = _build_facility_service(session)
    facility = await service.create_facility(body)
    return create_response(FacilityResponse.model_validate(facility).model_dump())


@router.get("")
async def handle_list_facilities(
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "view"),
    ),
    organization_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
) -> dict[str, object]:
    """List facilities with optional filters (internal).

    Args:
        session: Database session.
        user: Authenticated user claims.
        organization_id: Optional org filter.
        page: Page number.
        page_size: Items per page.
        status: Optional status filter.

    Returns:
        Success envelope with facility list and pagination.
    """
    _require_internal(user)
    service = _build_facility_service(session)
    facilities, total = await service.list_facilities(
        organization_id=organization_id,
        page=page,
        page_size=page_size,
        status=status,
    )
    return create_response(
        {
            "items": [FacilityResponse.model_validate(f).model_dump() for f in facilities],
            "pagination": PaginationMeta(
                page=page, page_size=page_size, total_count=total
            ).model_dump(),
        }
    )


@router.get("/{facility_id}")
async def handle_get_facility(
    facility_id: UUID,
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "view"),
    ),
) -> dict[str, object]:
    """Get a facility by ID (internal).

    Args:
        facility_id: Facility UUID.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with facility.
    """
    _require_internal(user)
    service = _build_facility_service(session)
    facility = await service.get_facility(facility_id)
    return create_response(FacilityResponse.model_validate(facility).model_dump())


@router.patch("/{facility_id}")
async def handle_update_facility(
    facility_id: UUID,
    body: FacilityUpdate,
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "edit"),
    ),
) -> dict[str, object]:
    """Update a facility (internal).

    Args:
        facility_id: Facility UUID.
        body: Fields to update.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with updated facility.
    """
    _require_internal(user)
    service = _build_facility_service(session)
    facility = await service.update_facility(facility_id, body)
    return create_response(FacilityResponse.model_validate(facility).model_dump())
