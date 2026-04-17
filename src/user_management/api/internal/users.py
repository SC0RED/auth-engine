"""Internal user API endpoints.

CRUD endpoints for App internal admins to manage users across all organizations.
All routes require is_internal=true and use plain sessions (no RLS).
Router prefix is /users (main.py adds /internal/v1).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.config import get_settings
from src.core.database.session import get_session
from src.core.middleware.permissions import check_requires_permission
from src.core.schemas.envelope import create_response
from src.logging import get_logger
from src.user_management.api.internal.dependencies import validate_internal_user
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

router = APIRouter(prefix="/users", tags=["internal-users"])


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
    organization_id: UUID | None = Query(None),
    role_id: UUID | None = Query(None),
    status: str | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_users", "view")),
) -> dict[str, object]:
    """List users across all organizations.

    Internal admins can filter by organization and see all users.
    """
    validate_internal_user(user)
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
    organization_id: UUID = Query(..., description="Organization ID for the new user"),
    is_internal_user: bool = Query(False, description="Create as internal user"),
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_users", "create")),
) -> dict[str, object]:
    """Create user with password in any organization (direct mode).

    Internal admins can create users in any organization or as internal users.
    """
    validate_internal_user(user)
    service = _build_user_service(session)

    created_user = await service.create_user_direct(
        data=body,
        organization_id=organization_id if not is_internal_user else None,
        is_internal=is_internal_user,
    )
    response_data = UserResponse.model_validate(created_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.post("/invite")
async def handle_create_user_invitation(
    body: UserInviteRequest,
    organization_id: UUID = Query(..., description="Organization ID for the new user"),
    is_internal_user: bool = Query(False, description="Create as internal user"),
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_users", "create")),
) -> dict[str, object]:
    """Create user via invitation in any organization.

    Internal admins can invite users to any organization or as internal users.
    """
    validate_internal_user(user)
    service = _build_user_service(session)

    created_user, _token = await service.create_user_invitation(
        data=body,
        organization_id=organization_id if not is_internal_user else None,
        is_internal=is_internal_user,
    )
    response_data = UserResponse.model_validate(created_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.get("/{user_id}")
async def handle_get_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_users", "view")),
) -> dict[str, object]:
    """Get single user by ID (any organization)."""
    validate_internal_user(user)
    service = _build_user_service(session)

    target_user = await service.get_user(user_id)

    return create_response(data=UserResponse.model_validate(target_user).model_dump())


@router.patch("/{user_id}")
async def handle_update_user(
    user_id: UUID,
    body: UserUpdate,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_users", "edit")),
) -> dict[str, object]:
    """Update user profile (any organization)."""
    validate_internal_user(user)
    service = _build_user_service(session)

    updated_user = await service.update_user(
        user_id=user_id,
        data=body,
        is_self_service=False,
    )
    response_data = UserResponse.model_validate(updated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.delete("/{user_id}")
async def handle_deactivate_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_users", "delete")),
) -> dict[str, object]:
    """Soft delete user (any organization)."""
    validate_internal_user(user)
    service = _build_user_service(session)

    deactivated_user = await service.deactivate_user(user_id)
    response_data = UserResponse.model_validate(deactivated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.patch("/{user_id}/role")
async def handle_assign_role(
    user_id: UUID,
    body: UserRoleAssignment,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_users", "edit")),
) -> dict[str, object]:
    """Assign role to user (any organization)."""
    validate_internal_user(user)
    service = _build_user_service(session)

    updated_user = await service.assign_role(user_id, body.role_id)
    response_data = UserResponse.model_validate(updated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.patch("/{user_id}/facilities")
async def handle_assign_facility_access(
    user_id: UUID,
    body: UserFacilityAssignment,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_users", "edit")),
) -> dict[str, object]:
    """Assign facility access to user (any organization)."""
    validate_internal_user(user)
    service = _build_user_service(session)

    updated_user = await service.assign_facility_access(user_id, body.facility_access)
    response_data = UserResponse.model_validate(updated_user).model_dump()
    await session.commit()

    return create_response(data=response_data)
