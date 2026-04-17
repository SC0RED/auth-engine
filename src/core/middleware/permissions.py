"""Permission enforcement dependencies for role-based access control.

This module provides FastAPI dependencies for checking user permissions
against required screen and action codes. Permissions are loaded from the
user's role and cached with a 60-second TTL to minimize database queries.

The permission system enforces fine-grained access control where each
endpoint can require specific screen+action combinations (e.g.,
"tenant_users:view", "tenant_roles:edit", "tenant_facilities:delete").

Usage:
    from src.core.middleware.permissions import check_requires_permission

    @router.get("/users")
    async def list_users(
        session: AsyncSession = Depends(get_tenant_scoped_session),
        user: UserClaims = Depends(get_current_user),
        _permission: None = Depends(
            check_requires_permission("tenant_users", "view")
        ),
    ):
        # User has been verified to have "tenant_users:view" permission
        return await user_service.list_users(session)
"""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from fastapi import Depends
from sqlalchemy import select

from src.auth.dependencies import get_current_user
from src.core.database.session import get_session
from src.core.error_codes import FORBIDDEN
from src.exceptions import AuthorizationError
from src.logging import get_logger
from src.user_management.models.role_permission import RolePermission
from src.user_management.models.screen import Screen

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.auth.models import UserClaims

logger = get_logger(__name__)

# Module-level permission cache with TTL
_PERMISSION_CACHE_TTL_SECONDS = 60
_permission_cache: dict[str, tuple[float, set[tuple[str, str]]]] = {}
_cache_lock = threading.Lock()

# Action flag to action code mapping
_ACTION_FLAGS = (
    ("can_view", "view"),
    ("can_create", "create"),
    ("can_edit", "edit"),
    ("can_delete", "delete"),
)


async def get_role_permissions(
    session: AsyncSession,
    role_id: UUID,
) -> set[tuple[str, str]]:
    """Load permissions for a role from the database with 60s TTL cache.

    Queries the role_permissions table joined with screens to build
    (screen_code, action_code) tuples. Results are cached per role_id
    with a 60-second TTL to minimize database queries.

    Args:
        session: Database session for querying permissions.
        role_id: The role ID to load permissions for.

    Returns:
        Set of (screen_code, action_code) tuples the role has access to.
    """
    cache_key = str(role_id)
    now = time.time()

    # Check cache
    with _cache_lock:
        if cache_key in _permission_cache:
            expires_at, cached_permissions = _permission_cache[cache_key]
            if now < expires_at:
                logger.debug(
                    "Permission cache hit",
                    extra={"role_id": cache_key},
                )
                return cached_permissions

    # Query database: join RolePermission with Screen
    result = await session.execute(
        select(
            Screen.code,
            RolePermission.can_view,
            RolePermission.can_create,
            RolePermission.can_edit,
            RolePermission.can_delete,
        )
        .join(Screen, RolePermission.screen_id == Screen.id)
        .where(RolePermission.role_id == role_id),
    )
    rows = result.all()

    # Build permission set from boolean flags
    permissions: set[tuple[str, str]] = set()
    for row in rows:
        screen_code = row[0]
        for flag_index, (_, action_code) in enumerate(_ACTION_FLAGS):
            if row[flag_index + 1]:
                permissions.add((screen_code, action_code))

    # Store in cache
    with _cache_lock:
        _permission_cache[cache_key] = (
            now + _PERMISSION_CACHE_TTL_SECONDS,
            permissions,
        )

    logger.debug(
        "Permission cache miss, loaded from database",
        extra={
            "role_id": cache_key,
            "permission_count": len(permissions),
        },
    )

    return permissions


async def load_user_permissions(
    user: UserClaims,
    session: AsyncSession,
) -> set[tuple[str, str]]:
    """Load all permissions for the authenticated user.

    Permissions are determined by the user's role. Each role has a set of
    RolePermission records that grant access to specific screen+action
    combinations.

    Internal users bypass permission checks entirely (they have superuser access).

    Args:
        user: Authenticated user claims.
        session: Database session for querying permissions.

    Returns:
        Set of (screen_code, action_code) tuples.
    """
    # Internal users have all permissions
    if user.is_internal:
        logger.debug("Internal user bypasses permission check")
        return {("*", "*")}

    # Tenant users: load role permissions from cache
    if not user.role_id:
        logger.warning(
            "User missing role_id",
            extra={"user_id": str(user.user_id)},
        )
        return set()

    # Get permissions from cache or database
    permissions = await get_role_permissions(session, user.role_id)

    logger.debug(
        "Loaded user permissions",
        extra={
            "user_id": str(user.user_id),
            "role_id": str(user.role_id),
            "permission_count": len(permissions),
        },
    )

    return permissions


def clear_permission_cache() -> None:
    """Clear the permission cache.

    Call this when role permissions are updated to force a reload
    on the next permission check.
    """
    with _cache_lock:
        _permission_cache.clear()


def invalidate_role_cache(role_id: UUID) -> None:
    """Invalidate cached permissions for a specific role.

    Call this when a role's permissions are updated.

    Args:
        role_id: The role ID whose cache entry should be removed.
    """
    cache_key = str(role_id)
    with _cache_lock:
        _permission_cache.pop(cache_key, None)


def check_requires_permission(
    screen_code: str,
    action_code: str,
) -> Callable[..., Awaitable[None]]:
    """Create a FastAPI dependency that enforces a required permission.

    This function returns a dependency that can be used in FastAPI route
    definitions to enforce that the authenticated user has a specific
    screen+action permission.

    The permission check uses cached role permissions with a 60-second TTL,
    so permission changes take effect within a minute across the system.

    Args:
        screen_code: The screen code to check (e.g., "tenant_users").
        action_code: The action code to check (e.g., "view", "create",
            "edit", "delete").

    Returns:
        A FastAPI dependency function that raises AuthorizationError if
        the user lacks the required permission.

    Example:
        @router.delete("/users/{user_id}")
        async def delete_user(
            user_id: UUID,
            user: UserClaims = Depends(get_current_user),
            session: AsyncSession = Depends(get_tenant_scoped_session),
            _: None = Depends(
                check_requires_permission("tenant_users", "delete")
            ),
        ):
            await user_service.delete_user(session, user_id)
            return {"status": "deleted"}
    """

    async def check_permission(
        user: UserClaims = Depends(get_current_user),
        session: AsyncSession = Depends(get_session),
    ) -> None:
        """Check if user has required permission.

        Args:
            user: Authenticated user claims.
            session: Database session for permission queries.

        Raises:
            AuthorizationError: If user lacks the required permission.
        """
        # Load user permissions
        permissions = await load_user_permissions(user, session)

        # Check if user has required permission or wildcard access
        required = (screen_code, action_code)
        wildcard = ("*", "*")

        if required in permissions or wildcard in permissions:
            logger.debug(
                "Permission check passed",
                extra={
                    "user_id": str(user.user_id),
                    "screen_code": screen_code,
                    "action_code": action_code,
                },
            )
            return

        # Permission denied
        logger.warning(
            "Permission denied",
            extra={
                "user_id": str(user.user_id),
                "organization_id": (str(user.organization_id) if user.organization_id else None),
                "screen_code": screen_code,
                "action_code": action_code,
            },
        )

        raise AuthorizationError(
            f"Insufficient permissions: {screen_code}:{action_code}",
            context={
                "error_code": FORBIDDEN,
                "screen_code": screen_code,
                "action_code": action_code,
            },
        )

    return check_permission
