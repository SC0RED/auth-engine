"""Tenant screen API endpoints.

Read-only endpoints for tenant users to view available screens.
Used by frontend to render permission checkbox grids.
Router prefix is /screens (main.py adds /api/v1).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.middleware.permissions import check_requires_permission
from src.core.schemas.envelope import create_response
from src.exceptions import NotFoundError
from src.logging import get_logger
from src.user_management.api.tenant.dependencies import (
    get_tenant_scoped_session,
    validate_tenant_user,
)
from src.user_management.models.screen import Screen
from src.user_management.schemas.screen import ScreenListResponse, ScreenResponse

logger = get_logger(__name__)

router = APIRouter(prefix="/screens", tags=["tenant-screens"])


@router.get("")
async def handle_list_screens(
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_roles", "view")),
) -> dict[str, object]:
    """List all tenant screens.

    Returns screens available to tenant users for permission assignment.
    """
    validate_tenant_user(user)

    result = await session.execute(
        select(Screen)
        .where(
            Screen.is_internal.is_(False),
            Screen.is_active.is_(True),
        )
        .order_by(Screen.display_order),
    )
    screens = result.scalars().all()

    response_data = ScreenListResponse(
        items=[ScreenResponse.model_validate(s) for s in screens],
        total=len(screens),
    )

    return create_response(data=response_data.model_dump())


@router.get("/{code}")
async def handle_get_screen(
    code: str,
    session: AsyncSession = Depends(get_tenant_scoped_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(check_requires_permission("tenant_roles", "view")),
) -> dict[str, object]:
    """Get single screen by code."""
    validate_tenant_user(user)

    result = await session.execute(
        select(Screen).where(Screen.code == code, Screen.is_internal.is_(False)),
    )
    screen = result.scalar_one_or_none()

    if not screen:
        raise NotFoundError(f"Screen {code} not found")

    return create_response(data=ScreenResponse.model_validate(screen).model_dump())
