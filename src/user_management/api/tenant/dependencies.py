"""Shared dependencies for tenant API routes.

Common dependency functions used across multiple tenant routers to enforce
RLS (Row-Level Security) and tenant access control.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session, set_tenant_context
from src.exceptions import AuthorizationError


async def get_tenant_scoped_session(
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
) -> AsyncSession:
    """Provide session with RLS tenant context set."""
    if user.organization_id is None:
        raise AuthorizationError("User is not associated with an organization")
    await set_tenant_context(session, tenant_id=str(user.organization_id))
    return session


def validate_tenant_user(user: UserClaims) -> UUID:
    """Validate user is a tenant user and return organization_id."""
    if user.is_internal or user.organization_id is None:
        raise AuthorizationError("Tenant access required")
    return user.organization_id
