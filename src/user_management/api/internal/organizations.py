"""Internal organization API endpoints.

Full CRUD + status management for internal (App) users.
Router prefix is /organizations (main.py adds /internal/v1).
"""

from __future__ import annotations

from uuid import UUID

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
from src.user_management.schemas.organization import (
    OrganizationCreate,
    OrganizationResponse,
    OrganizationStatusUpdate,
    OrganizationUpdate,
)
from src.user_management.services.organization_service import OrganizationService

logger = get_logger(__name__)

router = APIRouter(prefix="/organizations", tags=["internal-organizations"])


def _build_organization_service(session: AsyncSession) -> OrganizationService:
    """Build OrganizationService with session."""
    return OrganizationService(session=session)


def _require_internal(user: UserClaims) -> None:
    """Validate that the user is an internal user."""
    if not user.is_internal:
        raise AuthorizationError("Internal access required")


@router.post("")
async def handle_create_organization(
    body: OrganizationCreate,
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "create"),
    ),
) -> dict[str, object]:
    """Create a new organization.

    Args:
        body: Organization creation data.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with created organization.
    """
    _require_internal(user)
    service = _build_organization_service(session)
    org = await service.create_organization(body)
    return create_response(OrganizationResponse.model_validate(org).model_dump())


@router.get("")
async def handle_list_organizations(
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "view"),
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    parent_id: UUID | None = Query(default=None),
) -> dict[str, object]:
    """List organizations with optional filters.

    Args:
        session: Database session.
        user: Authenticated user claims.
        page: Page number.
        page_size: Items per page.
        status: Optional status filter.
        parent_id: Optional parent organization filter.

    Returns:
        Success envelope with organization list and pagination.
    """
    _require_internal(user)
    service = _build_organization_service(session)
    orgs, total = await service.list_organizations(
        page=page, page_size=page_size, status=status, parent_id=parent_id
    )
    return create_response(
        {
            "items": [OrganizationResponse.model_validate(o).model_dump() for o in orgs],
            "pagination": PaginationMeta(
                page=page, page_size=page_size, total_count=total
            ).model_dump(),
        }
    )


@router.get("/{organization_id}")
async def handle_get_organization(
    organization_id: UUID,
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "view"),
    ),
) -> dict[str, object]:
    """Get an organization by ID.

    Args:
        organization_id: Organization UUID.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with organization.
    """
    _require_internal(user)
    service = _build_organization_service(session)
    org = await service.get_organization(organization_id)
    return create_response(OrganizationResponse.model_validate(org).model_dump())


@router.patch("/{organization_id}")
async def handle_update_organization(
    organization_id: UUID,
    body: OrganizationUpdate,
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "edit"),
    ),
) -> dict[str, object]:
    """Update an organization.

    Args:
        organization_id: Organization UUID.
        body: Fields to update.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with updated organization.
    """
    _require_internal(user)
    service = _build_organization_service(session)
    org = await service.update_organization(organization_id, body)
    return create_response(OrganizationResponse.model_validate(org).model_dump())


@router.patch("/{organization_id}/status")
async def handle_update_organization_status(
    organization_id: UUID,
    body: OrganizationStatusUpdate,
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "edit"),
    ),
) -> dict[str, object]:
    """Update organization status (suspend, churn, reactivate).

    Args:
        organization_id: Organization UUID.
        body: New status.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with updated organization.
    """
    _require_internal(user)
    service = _build_organization_service(session)
    org = await service.update_status(organization_id, body.status)
    return create_response(OrganizationResponse.model_validate(org).model_dump())
