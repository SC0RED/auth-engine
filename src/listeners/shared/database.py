"""Database utilities for listener Lambdas.

Provides async session creation for short-lived listener Lambda invocations.
Unlike the main API which maintains connection pools, listeners create
one-off sessions that are disposed after the handler completes.

Usage:
    from src.listeners.shared.database import get_listener_session

    async with get_listener_session() as session:
        result = await session.execute(select(User))
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from src.database.engine import read_database_secret
from src.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

logger = get_logger(__name__)


@asynccontextmanager
async def get_listener_session() -> AsyncGenerator[AsyncSession, None]:
    """Create a one-off database session for listener Lambda invocations.

    Listeners are short-lived functions that don't maintain connection pools.
    Each invocation creates a new engine and session, which are disposed
    after the handler completes.

    Reads credentials from Secrets Manager via DATABASE_SECRET_ARN, with
    connection host/port/dbname from environment variables.

    Yields:
        An async SQLAlchemy session.

    Raises:
        ValueError: If DATABASE_SECRET_ARN environment variable is not set.
    """
    secret_arn = os.getenv("DATABASE_SECRET_ARN")
    if not secret_arn:
        error_message = "DATABASE_SECRET_ARN environment variable not set"
        raise ValueError(error_message)

    region = os.getenv("AWS_REGION", "us-east-1")
    credentials = read_database_secret(secret_arn, region)
    host = os.getenv("DATABASE_HOST", "localhost")
    port = os.getenv("DATABASE_PORT", "5432")
    dbname = os.getenv("DATABASE_NAME", "app")

    url = (
        f"postgresql+asyncpg://{credentials['username']}:{credentials['password']}"
        f"@{host}:{port}/{dbname}"
    )

    # Create engine with minimal pool settings for one-off sessions
    engine = create_async_engine(
        url,
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
        echo=False,
        connect_args={"server_settings": {"app.is_internal": "true"}},
    )

    # Create session
    async with AsyncSession(engine, expire_on_commit=False) as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            # Dispose engine to close connections
            await engine.dispose()
