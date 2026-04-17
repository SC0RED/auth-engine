"""Internal tenant data access endpoints.

Read-only, consent-gated endpoints for App internal admins to view
a specific tenant's data for support and troubleshooting purposes.

Every endpoint verifies (via the ``ConsentedOrgDep`` dependency):
1. The caller is an internal user.
2. The caller has ``internal_tenant_data:view`` permission.
3. The target organization exists.
4. The organization has consented via ``allow_platform_admin_access``.
5. RLS is scoped to the target organization before querying data.

Router prefix is /tenant (main.py adds /internal/v1).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session, set_tenant_context
from src.core.middleware.permissions import check_requires_permission
from src.core.schemas.envelope import create_response
from src.core.schemas.pagination import PaginationMeta
from src.exceptions import AuthorizationError
from src.logging import get_logger
from src.user_management.api.internal.dependencies import validate_internal_user
from src.user_management.models.audit_log import AuditLog
from src.user_management.models.organization import Organization
from src.user_management.schemas.audit_log import AuditLogResponse
from src.user_management.schemas.facility import FacilityResponse
from src.user_management.schemas.organization import OrganizationResponse
from src.user_management.schemas.role import RoleResponse
from src.user_management.schemas.user import UserResponse
from src.user_management.services.facility_service import FacilityService
from src.user_management.services.organization_service import OrganizationService
from src.user_management.services.role_service import RoleService
from src.user_management.services.user_service import UserService

logger = get_logger(__name__)

router = APIRouter(prefix="/tenant", tags=["internal-tenant-data"])

# ---------------------------------------------------------------------------
# Dependency type aliases
# ---------------------------------------------------------------------------

SessionDep = Annotated[AsyncSession, Depends(get_session)]
CurrentUserDep = Annotated[UserClaims, Depends(get_current_user)]
ViewPermissionDep = Annotated[
    None,
    Depends(check_requires_permission("internal_tenant_data", "view")),
]


async def _verify_consent_and_scope_session(
    organization_id: UUID,
    session: SessionDep,
    user: CurrentUserDep,
    _permission: ViewPermissionDep,
) -> Organization:
    """Dependency that gates every tenant-data endpoint.

    Verifies the caller is internal, the organization exists and has
    consented to platform admin access, then sets the RLS tenant context.

    Returns:
        The target Organization instance.

    Raises:
        AuthorizationError: If the caller is not internal or the org
            has not consented to platform admin access.
        NotFoundError: If the organization does not exist.
    """
    validate_internal_user(user)
    service = OrganizationService(session=session)
    organization = await service.get_organization(organization_id)
    if not organization.allow_platform_admin_access:
        raise AuthorizationError(
            "Organization has not consented to platform admin data access",
            context={"organization_id": str(organization_id)},
        )
    await set_tenant_context(session, tenant_id=str(organization_id))
    return organization


ConsentedOrgDep = Annotated[Organization, Depends(_verify_consent_and_scope_session)]


async def _verify_internal_and_scope_session(
    organization_id: UUID,
    session: SessionDep,
    user: CurrentUserDep,
    _permission: ViewPermissionDep,
) -> Organization:
    """Dependency for audit endpoints that bypasses the consent gate.

    Internal admins must always be able to view audit logs for compliance
    and security purposes, regardless of consent status.

    Returns:
        The target Organization instance.

    Raises:
        AuthorizationError: If the caller is not internal.
        NotFoundError: If the organization does not exist.
    """
    validate_internal_user(user)
    service = OrganizationService(session=session)
    organization = await service.get_organization(organization_id)
    await set_tenant_context(session, tenant_id=str(organization_id))
    return organization


InternalOrgDep = Annotated[Organization, Depends(_verify_internal_and_scope_session)]


@router.get("/{organization_id}")
async def handle_get_tenant_organization(
    organization: ConsentedOrgDep,
) -> dict[str, object]:
    """Get a tenant's organization details."""
    return create_response(OrganizationResponse.model_validate(organization).model_dump())


@router.get("/{organization_id}/users")
async def handle_list_tenant_users(
    session: SessionDep,
    organization: ConsentedOrgDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict[str, object]:
    """List users for a tenant organization."""
    service = UserService(session=session)
    users, total = await service.list_users(
        organization_id=organization.id,
        page=page,
        page_size=page_size,
    )
    return create_response(
        {
            "items": [UserResponse.model_validate(item).model_dump() for item in users],
            "pagination": PaginationMeta(
                page=page, page_size=page_size, total_count=total
            ).model_dump(),
        }
    )


@router.get("/{organization_id}/users/{user_id}")
async def handle_get_tenant_user(
    user_id: UUID,
    session: SessionDep,
    organization: ConsentedOrgDep,
) -> dict[str, object]:
    """Get a specific user within a tenant organization.

    RLS ensures the user belongs to the target organization.
    """
    service = UserService(session=session)
    tenant_user = await service.get_user(user_id, organization_id=organization.id)
    return create_response(UserResponse.model_validate(tenant_user).model_dump())


@router.get("/{organization_id}/roles")
async def handle_list_tenant_roles(
    session: SessionDep,
    organization: ConsentedOrgDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    """List roles for a tenant organization."""
    service = RoleService(session=session)
    roles, total = await service.list_roles(
        organization_id=organization.id,
        page=page,
        page_size=page_size,
    )
    return create_response(
        {
            "items": [RoleResponse.model_validate(item).model_dump() for item in roles],
            "pagination": PaginationMeta(
                page=page, page_size=page_size, total_count=total
            ).model_dump(),
        }
    )


@router.get("/{organization_id}/roles/{role_id}")
async def handle_get_tenant_role(
    role_id: UUID,
    session: SessionDep,
    organization: ConsentedOrgDep,
) -> dict[str, object]:
    """Get a specific role within a tenant organization.

    RLS ensures the role belongs to the target organization.
    """
    service = RoleService(session=session)
    role = await service.get_role(role_id, organization_id=organization.id)
    return create_response(RoleResponse.model_validate(role).model_dump())


@router.get("/{organization_id}/facilities")
async def handle_list_tenant_facilities(
    session: SessionDep,
    organization: ConsentedOrgDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict[str, object]:
    """List facilities for a tenant organization."""
    service = FacilityService(session=session)
    facilities, total = await service.list_facilities(
        organization_id=organization.id,
        page=page,
        page_size=page_size,
    )
    return create_response(
        {
            "items": [FacilityResponse.model_validate(item).model_dump() for item in facilities],
            "pagination": PaginationMeta(
                page=page, page_size=page_size, total_count=total
            ).model_dump(),
        }
    )


@router.get("/{organization_id}/facilities/{facility_id}")
async def handle_get_tenant_facility(
    facility_id: UUID,
    session: SessionDep,
    organization: ConsentedOrgDep,
) -> dict[str, object]:
    """Get a specific facility within a tenant organization.

    RLS ensures the facility belongs to the target organization.
    """
    service = FacilityService(session=session)
    facility = await service.get_facility(facility_id, organization_id=organization.id)
    return create_response(FacilityResponse.model_validate(facility).model_dump())


@router.get("/{organization_id}/audit-logs")
async def handle_list_tenant_audit_logs(
    session: SessionDep,
    organization: InternalOrgDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    action: Annotated[str | None, Query()] = None,
    resource_type: Annotated[str | None, Query()] = None,
) -> dict[str, object]:
    """List audit logs for a tenant organization.

    Optional filters by action and resource_type.
    """
    query = select(AuditLog).where(AuditLog.organization_id == organization.id)
    if action is not None:
        query = query.where(AuditLog.action == action)
    if resource_type is not None:
        query = query.where(AuditLog.resource_type == resource_type)
    query = query.order_by(AuditLog.timestamp.desc())

    count_query = select(func.count()).select_from(query.subquery())
    total_result = await session.execute(count_query)
    total = total_result.scalar_one()

    offset = (page - 1) * page_size
    paginated_query = query.offset(offset).limit(page_size)
    result = await session.execute(paginated_query)
    logs = result.scalars().all()

    return create_response(
        {
            "items": [AuditLogResponse.model_validate(log).model_dump() for log in logs],
            "pagination": PaginationMeta(
                page=page, page_size=page_size, total_count=total
            ).model_dump(),
        }
    )
