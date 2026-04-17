"""Tenant organization API endpoints.

Endpoints for tenant users to view and update their own organization.
Router prefix is /organizations (main.py adds /api/v1).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session, set_tenant_context
from src.core.middleware.permissions import check_requires_permission
from src.core.schemas.envelope import create_response
from src.exceptions import AuthorizationError
from src.logging import get_logger
from src.user_management.schemas.organization import (
    ManagementConfigUpdate,
    OrganizationResponse,
    OrganizationUpdate,
)
from src.user_management.services.management_config_service import ManagementConfigService
from src.user_management.services.organization_service import OrganizationService

logger = get_logger(__name__)

router = APIRouter(prefix="/organizations", tags=["tenant-organizations"])


async def _get_tenant_scoped_session(
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
) -> AsyncSession:
    """Provide a session with RLS tenant context set."""
    if user.organization_id is None:
        raise AuthorizationError("User is not associated with an organization")
    await set_tenant_context(session, tenant_id=str(user.organization_id))
    return session


def _build_organization_service(session: AsyncSession) -> OrganizationService:
    """Build OrganizationService with session."""
    return OrganizationService(session=session)


def _build_management_config_service(session: AsyncSession) -> ManagementConfigService:
    """Build ManagementConfigService with session."""
    return ManagementConfigService(session=session)


def _require_organization_id(user: UserClaims) -> UUID:
    """Validate that the user belongs to an organization and return the ID."""
    if user.organization_id is None:
        raise AuthorizationError("User is not associated with an organization")
    return user.organization_id


@router.get("/me")
async def handle_get_my_organization(
    session: AsyncSession = Depends(_get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("tenant_organization_profile", "view"),
    ),
) -> dict[str, object]:
    """Get the current user's organization.

    Args:
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with organization response.
    """
    organization_id = _require_organization_id(user)
    service = _build_organization_service(session)
    org = await service.get_organization(organization_id)
    return create_response(OrganizationResponse.model_validate(org).model_dump())


@router.patch("/me")
async def handle_update_my_organization(
    body: OrganizationUpdate,
    *,
    session: AsyncSession = Depends(_get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("tenant_organization_profile", "edit"),
    ),
) -> dict[str, object]:
    """Update the current user's organization.

    Args:
        body: Fields to update.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with updated organization.
    """
    organization_id = _require_organization_id(user)
    service = _build_organization_service(session)
    org = await service.update_organization(organization_id, body)
    return create_response(OrganizationResponse.model_validate(org).model_dump())


@router.get("/me/management-config")
async def handle_get_management_config(
    session: AsyncSession = Depends(_get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("tenant_organization_profile", "view"),
    ),
) -> dict[str, object]:
    """Get management config for the current user's organization.

    Args:
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with management config.
    """
    organization_id = _require_organization_id(user)
    service = _build_management_config_service(session)
    config = await service.get_management_config(organization_id)
    return create_response(config.model_dump())


@router.patch("/me/management-config")
async def handle_update_management_config(
    body: ManagementConfigUpdate,
    *,
    session: AsyncSession = Depends(_get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("tenant_organization_profile", "edit"),
    ),
) -> dict[str, object]:
    """Update management config for the current user's organization.

    Args:
        body: Config fields to update.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with updated management config.
    """
    organization_id = _require_organization_id(user)
    service = _build_management_config_service(session)
    config = await service.update_management_config(organization_id, body)
    return create_response(config.model_dump())
