"""Pagination utility for SQLAlchemy queries.

Provides a helper that applies LIMIT/OFFSET to async SQLAlchemy queries
and returns both the paginated results and the total count.

Usage:
    from src.core.utils.pagination import paginate_query

    results, total = await paginate_query(
        session=session,
        query=select(User).where(User.is_active == True),
        page=1,
        page_size=20,
    )
"""

from typing import Any, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

T = TypeVar("T")


async def paginate_query(
    session: AsyncSession,
    query: Select[Any],
    *,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Any], int]:
    """Apply pagination to a SQLAlchemy query.

    Executes two queries: one for the total count and one for the
    paginated results.

    Args:
        session: The async database session.
        query: The base SQLAlchemy SELECT query.
        page: Page number (1-indexed).
        page_size: Number of items per page.

    Returns:
        Tuple of (results list, total count).
    """
    count_query = select(func.count()).select_from(query.subquery())
    count_result = await session.execute(count_query)
    total_count = count_result.scalar_one()

    offset = (page - 1) * page_size
    paginated_query = query.limit(page_size).offset(offset)
    result = await session.execute(paginated_query)
    items = list(result.scalars().all())

    return items, total_count
