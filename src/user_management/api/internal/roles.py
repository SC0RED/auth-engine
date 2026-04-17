"""Internal role API endpoints.

CRUD endpoints for App internal admins to manage roles across all organizations.
All routes require is_internal=true and use plain sessions (no RLS).
Router prefix is /roles (main.py adds /internal/v1).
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
from src.logging import get_logger
from src.user_management.api.internal.dependencies import validate_internal_user
from src.user_management.api.utils import build_paginated_response
from src.user_management.schemas.role import (
    RoleCreate,
    RoleResponse,
    RoleUpdate,
)
from src.user_management.services.role_service import RoleService

logger = get_logger(__name__)

router = APIRouter(prefix="/roles", tags=["internal-roles"])


def _build_role_service(session: AsyncSession) -> RoleService:
    """Build RoleService with session."""
    return RoleService(session=session)


@router.get("")
async def handle_list_roles(
    organization_id: UUID | None = Query(None),
    include_system_roles: bool = Query(True),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_roles", "view")),
) -> dict[str, object]:
    """List roles across all organizations.

    Internal admins can filter by organization and see all roles.
    """
    validate_internal_user(user)
    service = _build_role_service(session)

    roles, total = await service.list_roles(
        organization_id=organization_id,
        include_system_roles=include_system_roles,
        page=page,
        page_size=page_size,
    )

    return build_paginated_response(
        items=roles,
        response_model=RoleResponse,
        page=page,
        page_size=page_size,
        total_count=total,
    )


@router.post("")
async def handle_create_role(
    body: RoleCreate,
    organization_id: UUID | None = Query(None, description="Organization ID (null for internal)"),
    is_internal_role: bool = Query(False, description="Create as internal role"),
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_roles", "create")),
) -> dict[str, object]:
    """Create custom role in any organization.

    Internal admins can create roles in any organization or as internal roles.
    """
    validate_internal_user(user)
    service = _build_role_service(session)

    created_role = await service.create_role(
        data=body,
        organization_id=organization_id,
        is_internal=is_internal_role,
    )
    response_data = RoleResponse.model_validate(created_role).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.get("/{role_id}")
async def handle_get_role(
    role_id: UUID,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_roles", "view")),
) -> dict[str, object]:
    """Get single role by ID (any organization)."""
    validate_internal_user(user)
    service = _build_role_service(session)

    role = await service.get_role(role_id)

    return create_response(data=RoleResponse.model_validate(role).model_dump())


@router.patch("/{role_id}")
async def handle_update_role(
    role_id: UUID,
    body: RoleUpdate,
    is_internal_role: bool = Query(False, description="Whether this is an internal role"),
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_roles", "edit")),
) -> dict[str, object]:
    """Update role (any organization).

    System roles cannot be updated.
    """
    validate_internal_user(user)
    service = _build_role_service(session)

    updated_role = await service.update_role(
        role_id=role_id,
        data=body,
        is_internal=is_internal_role,
    )
    response_data = RoleResponse.model_validate(updated_role).model_dump()
    await session.commit()

    return create_response(data=response_data)


@router.delete("/{role_id}")
async def handle_delete_role(
    role_id: UUID,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("internal_roles", "delete")),
) -> dict[str, object]:
    """Delete custom role (any organization).

    System roles cannot be deleted.
    Roles with active users cannot be deleted.
    """
    validate_internal_user(user)
    service = _build_role_service(session)

    await service.delete_role(role_id)
    await session.commit()

    return create_response(data={"message": "Role deleted successfully"})
