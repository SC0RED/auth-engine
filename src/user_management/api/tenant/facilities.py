"""Tenant facility API endpoints.

CRUD endpoints for tenant users to manage their own facilities.
Router prefix is /facilities (main.py adds /api/v1).
"""

from __future__ import annotations

from uuid import UUID

import boto3
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.middleware.permissions import check_requires_permission
from src.core.schemas.envelope import create_response
from src.core.schemas.pagination import PaginationMeta
from src.exceptions import AuthorizationError
from src.logging import get_logger
from src.user_management.api.tenant.dependencies import (
    get_tenant_scoped_session,
    validate_tenant_user,
)
from src.user_management.schemas.facility import (
    FacilityCreate,
    FacilityResponse,
    FacilityUpdate,
)
from src.user_management.services.facility_service import FacilityService

logger = get_logger(__name__)

router = APIRouter(prefix="/facilities", tags=["tenant-facilities"])


def _build_facility_service(session: AsyncSession) -> FacilityService:
    """Build FacilityService with session and location client for geocoding."""
    return FacilityService(session=session, location_client=boto3.client("location"))


@router.post("")
async def handle_create_facility(
    body: FacilityCreate,
    *,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_facilities", "create")),
) -> dict[str, object]:
    """Create a facility for the user's organization.

    Args:
        body: Facility creation data.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with created facility.
    """
    organization_id = validate_tenant_user(user)
    if body.organization_id != organization_id:
        raise AuthorizationError("Cannot create facility for a different organization")
    service = _build_facility_service(session)
    facility = await service.create_facility(body)
    return create_response(FacilityResponse.model_validate(facility).model_dump())


@router.get("")
async def handle_list_facilities(
    *,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_facilities", "view")),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
) -> dict[str, object]:
    """List facilities for the user's organization.

    Args:
        session: Database session.
        user: Authenticated user claims.
        page: Page number.
        page_size: Items per page.
        status: Optional status filter.

    Returns:
        Success envelope with facility list and pagination.
    """
    validate_tenant_user(user)
    service = _build_facility_service(session)
    facilities, total = await service.list_facilities(
        organization_id=user.organization_id,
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
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_facilities", "view")),
) -> dict[str, object]:
    """Get a specific facility.

    Args:
        facility_id: Facility UUID.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with facility.
    """
    validate_tenant_user(user)
    service = _build_facility_service(session)
    facility = await service.get_facility(facility_id, organization_id=user.organization_id)
    return create_response(FacilityResponse.model_validate(facility).model_dump())


@router.patch("/{facility_id}")
async def handle_update_facility(
    facility_id: UUID,
    body: FacilityUpdate,
    *,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_facilities", "edit")),
) -> dict[str, object]:
    """Update a facility.

    Args:
        facility_id: Facility UUID.
        body: Fields to update.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with updated facility.
    """
    validate_tenant_user(user)
    service = _build_facility_service(session)
    facility = await service.update_facility(
        facility_id, body, organization_id=user.organization_id
    )
    return create_response(FacilityResponse.model_validate(facility).model_dump())


@router.post("/{facility_id}/deactivate")
async def handle_deactivate_facility(
    facility_id: UUID,
    *,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_facilities", "delete")),
) -> dict[str, object]:
    """Deactivate a facility.

    Args:
        facility_id: Facility UUID.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with deactivated facility.
    """
    validate_tenant_user(user)
    service = _build_facility_service(session)
    facility = await service.deactivate_facility(facility_id, organization_id=user.organization_id)
    return create_response(FacilityResponse.model_validate(facility).model_dump())
