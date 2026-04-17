"""Database session management with RLS context injection.

Provides FastAPI dependencies for creating async database sessions with
PostgreSQL Row-Level Security (RLS) context via SET LOCAL variables.

get_session() provides a basic session without RLS context (for auth routes).
get_tenant_session() injects tenant context from authenticated user claims.

Design Patterns:
    - Proxy: Session wrapper intercepts DB access to inject tenant context

Usage:
    from src.core.database.session import get_tenant_session

    @router.get("/users")
    async def list_users(
        session: AsyncSession = Depends(get_tenant_session),
        user: UserClaims = Depends(get_current_user),
    ):
        result = await session.execute(select(User))
        return result.scalars().all()
"""

from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database.engine import get_session_maker

if TYPE_CHECKING:
    from src.auth.models import UserClaims


async def set_tenant_context(
    session: AsyncSession,
    *,
    tenant_id: str,
) -> None:
    """Set the tenant context for RLS enforcement.

    Executes SET LOCAL to scope the current transaction to a specific
    tenant. SET LOCAL applies only within the current transaction,
    not the entire connection.

    Args:
        session: The async database session.
        tenant_id: The organization ID to scope queries to.

    Raises:
        ValueError: If tenant_id is not a valid UUID.
    """
    # Validate tenant_id is a valid UUID to prevent SQL injection
    try:
        UUID(tenant_id)
    except (ValueError, AttributeError) as error:
        message = f"Invalid tenant_id: {tenant_id}"
        raise ValueError(message) from error

    # Opt out of the connection-level is_internal bypass for tenant-scoped queries
    await session.execute(text("SET LOCAL app.is_internal = 'false'"))
    # SET LOCAL doesn't support parameterized queries, so we use f-string
    # after validating the UUID format above
    await session.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_id}'"))


async def set_internal_context(session: AsyncSession) -> None:
    """Set the internal admin context for RLS bypass.

    Internal users need cross-tenant access. This sets the bypass
    flag that the RLS policy checks.

    Args:
        session: The async database session.
    """
    await session.execute(text("SET LOCAL app.is_internal = 'true'"))


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that provides an async database session.

    Creates a session from the shared session maker, yields it for
    use in the request handler, and ensures cleanup on completion.

    The session is committed if the handler succeeds, rolled back
    on exception.

    Use this for routes that don't require RLS context (e.g., auth routes).
    For tenant-scoped routes, use get_tenant_session() instead.

    Yields:
        An async SQLAlchemy session.
    """
    session_maker = get_session_maker()
    async with session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_tenant_session(
    user: "UserClaims",
    session: AsyncSession,
) -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that provides a session with RLS context.

    Wraps get_session() and injects tenant context via SET LOCAL variables.
    The RLS context is scoped to the current transaction and automatically
    cleaned up when the transaction commits or rolls back.

    Internal users get the is_internal flag set, which bypasses RLS policies
    for cross-tenant data access. Tenant users get their organization_id set,
    which enforces RLS filtering to their own tenant data.

    Args:
        user: Authenticated user claims from JWT.
        session: Base database session from get_session().

    Yields:
        An async SQLAlchemy session with RLS context configured.

    Example:
        @router.get("/users")
        async def list_users(
            session: AsyncSession = Depends(get_tenant_session),
            user: UserClaims = Depends(get_current_user),
        ):
            # Session automatically filters by user.organization_id via RLS
            result = await session.execute(select(User))
            return result.scalars().all()
    """
    # Set RLS context based on user type
    if user.is_internal:
        await set_internal_context(session)
    elif user.organization_id:
        await set_tenant_context(session, tenant_id=str(user.organization_id))

    yield session
