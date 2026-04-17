"""Tenant user API endpoints.

CRUD endpoints for tenant users to manage users within their own organization.
All routes are RLS-scoped and require tenant user authentication.
Router prefix is /users (main.py adds /api/v1).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.config import get_settings
from src.core.middleware.permissions import check_requires_permission
from src.core.schemas.envelope import create_response
from src.exceptions import AuthorizationError
from src.logging import get_logger
from src.user_management.api.tenant.dependencies import (
    get_tenant_scoped_session,
    validate_tenant_user,
)
from src.user_management.api.utils import build_paginated_response
from src.user_management.schemas.user import (
    UserCreate,
    UserFacilityAssignment,
    UserInviteRequest,
    UserResponse,
    UserRoleAssignment,
    UserUpdate,
)
from src.user_management.services.cognito_service import CognitoService
from src.user_management.services.local_auth_provider import LocalAuthProvider
from src.user_management.services.user_service import UserService

logger = get_logger(__name__)

router = APIRouter(prefix="/users", tags=["tenant-users"])


def _build_user_service(session: AsyncSession) -> UserService:
    """Build UserService with configured auth provider."""
    settings = get_settings()
    if settings.auth_provider == "local":
        provider = LocalAuthProvider(session=session)
    else:
        provider = CognitoService(
            user_pool_id=settings.cognito_user_pool_id,
            client_id=settings.cognito_app_client_id,
        )
    return UserService(session=session, cognito=provider)


@router.get("")
async def handle_list_users(
    role_id: UUID | None = Query(None),
    status: str | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_users", "view")),
) -> dict[str, object]:
    """List users in authenticated user's organization.

    Supports filtering by role, status, and search query.
    Results are paginated.
    """
    organization_id = validate_tenant_user(user)
    service = _build_user_service(session)

    users, total = await service.list_users(
        organization_id=organization_id,
        role_id=role_id,
        status=status,
        search=search,
        page=page,
        page_size=page_size,
    )

    return build_paginated_response(
        items=users,
        response_model=UserResponse,
        page=page,
        page_size=page_size,
        total_count=total,
    )


@router.post("")
async def handle_create_user_direct(
    body: UserCreate,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_users", "create")),
) -> dict[str, object]:
    """Create user with password (direct mode).

    Admin sets password, user forced to change on first login.
    """
    organization_id = validate_tenant_user(user)
    service = _build_user_service(session)

    created_user = await service.create_user_direct(
        data=body,
        organization_id=organization_id,
        is_internal=False,
    )
    response_data = UserResponse.model_validate(created_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.post("/invite")
async def handle_create_user_invitation(
    body: UserInviteRequest,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_users", "create")),
) -> dict[str, object]:
    """Create user via invitation (invitation mode).

    User sets own password via signup link.
    """
    organization_id = validate_tenant_user(user)
    service = _build_user_service(session)

    created_user, _token = await service.create_user_invitation(
        data=body,
        organization_id=organization_id,
        is_internal=False,
    )
    response_data = UserResponse.model_validate(created_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.get("/me")
async def handle_get_current_user_profile(
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
) -> dict[str, object]:
    """Get current user's profile."""
    organization_id = validate_tenant_user(user)
    if user.user_id is None:
        raise AuthorizationError("User ID is required")
    service = _build_user_service(session)

    current_user = await service.get_user(user.user_id, organization_id=organization_id)

    return create_response(data=UserResponse.model_validate(current_user).model_dump())


@router.patch("/me")
async def handle_update_current_user_profile(
    body: UserUpdate,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
) -> dict[str, object]:
    """Update current user's profile (self-service).

    Can update name and phone only.
    """
    organization_id = validate_tenant_user(user)
    if user.user_id is None:
        raise AuthorizationError("User ID is required")
    service = _build_user_service(session)

    updated_user = await service.update_user(
        user_id=user.user_id,
        data=body,
        is_self_service=True,
        organization_id=organization_id,
    )
    response_data = UserResponse.model_validate(updated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.get("/{user_id}")
async def handle_get_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_users", "view")),
) -> dict[str, object]:
    """Get single user by ID."""
    organization_id = validate_tenant_user(user)
    service = _build_user_service(session)

    target_user = await service.get_user(user_id, organization_id=organization_id)

    return create_response(data=UserResponse.model_validate(target_user).model_dump())


@router.patch("/{user_id}")
async def handle_update_user(
    user_id: UUID,
    body: UserUpdate,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_users", "edit")),
) -> dict[str, object]:
    """Update user profile (admin)."""
    organization_id = validate_tenant_user(user)
    service = _build_user_service(session)

    updated_user = await service.update_user(
        user_id=user_id,
        data=body,
        is_self_service=False,
        organization_id=organization_id,
    )
    response_data = UserResponse.model_validate(updated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.delete("/{user_id}")
async def handle_deactivate_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_users", "delete")),
) -> dict[str, object]:
    """Soft delete user (deactivate)."""
    organization_id = validate_tenant_user(user)
    service = _build_user_service(session)

    deactivated_user = await service.deactivate_user(user_id, organization_id=organization_id)
    response_data = UserResponse.model_validate(deactivated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.patch("/{user_id}/role")
async def handle_assign_role(
    user_id: UUID,
    body: UserRoleAssignment,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_users", "edit")),
) -> dict[str, object]:
    """Assign role to user."""
    organization_id = validate_tenant_user(user)
    service = _build_user_service(session)

    updated_user = await service.assign_role(user_id, body.role_id, organization_id=organization_id)
    response_data = UserResponse.model_validate(updated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.patch("/{user_id}/facilities")
async def handle_assign_facility_access(
    user_id: UUID,
    body: UserFacilityAssignment,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_users", "edit")),
) -> dict[str, object]:
    """Assign facility access to user."""
    organization_id = validate_tenant_user(user)
    service = _build_user_service(session)

    updated_user = await service.assign_facility_access(
        user_id, body.facility_access, organization_id=organization_id
    )
    response_data = UserResponse.model_validate(updated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)
