"""Async SQLAlchemy engine factory.

Provides a module-level engine and session maker using the Singleton State
pattern (same as src/logging/logger.py). The engine is created once on first
access and reused for all subsequent calls.

Design Patterns:
    - Singleton State: Module-level engine, one-time creation
    - Factory: get_engine() and get_session_maker() produce configured objects

Usage:
    from src.core.database.engine import get_engine, get_session_maker

    engine = get_engine()
    session_maker = get_session_maker()
"""

from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.config import get_settings
from src.database.engine import get_database_url


@dataclass
class EngineState:
    """Internal state for database engine.

    Attributes:
        engine: The async SQLAlchemy engine instance.
        session_maker: The async session factory.
    """

    engine: AsyncEngine | None = field(default=None)
    session_maker: async_sessionmaker[AsyncSession] | None = field(default=None)


_state = EngineState()


def get_engine() -> AsyncEngine:
    """Get the async SQLAlchemy engine.

    Creates the engine on first call using database_url from Settings.
    Subsequent calls return the same engine instance.

    Returns:
        The async SQLAlchemy engine.
    """
    if _state.engine is None:
        settings = get_settings()
        url = settings.database_url if settings.database_url else get_database_url(settings)
        connect_args: dict[str, object] = {
            "server_settings": {
                "app.is_internal": "true",
                "app.current_tenant_id": "00000000-0000-0000-0000-000000000000",
            },
        }
        if settings.database_secret_arn:
            connect_args["ssl"] = True
        _state.engine = create_async_engine(
            url=url,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            echo=False,
            connect_args=connect_args,
        )
    return _state.engine


def get_session_maker() -> async_sessionmaker[AsyncSession]:
    """Get the async session factory.

    Creates the session maker on first call, bound to the engine.
    Uses expire_on_commit=False so objects remain usable after commit.

    Returns:
        The async session factory.
    """
    if _state.session_maker is None:
        engine = get_engine()
        _state.session_maker = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _state.session_maker


def reset_engine() -> None:
    """Reset engine state. Primarily for testing."""
    _state.engine = None
    _state.session_maker = None
