"""Base factory classes for test data creation.

Provides an async-compatible SQLAlchemy factory base class and a
session injection helper. Concrete factories (added in Session 5+)
subclass AsyncModelFactory and set Meta.model.

Usage:
    from tests.factories.base import AsyncModelFactory

    class OrganizationFactory(AsyncModelFactory):
        class Meta:
            model = Organization

        name = factory.Faker("company")
"""

import factory
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session


class AsyncModelFactory(factory.Factory):
    """Base factory for all SQLAlchemy model factories.

    Creates model instances without automatic persistence. Tests can
    use the async_create() helper to properly persist instances via
    the async session.

    Concrete factories must set Meta.model to their SQLAlchemy model class.
    """

    _session: Session | None = None

    class Meta:
        abstract = True

    @classmethod
    async def async_create(cls, session: AsyncSession, **kwargs):
        """Create and persist an instance using an async session.

        Args:
            session: The async SQLAlchemy session.
            **kwargs: Attributes to pass to the factory.

        Returns:
            The created and persisted model instance.
        """
        instance = cls.build(**kwargs)
        session.add(instance)
        await session.flush()
        return instance


def set_factory_session(session: Session) -> None:
    """Inject the test session - kept for backwards compatibility.

    With async-only persistence, this is no longer strictly needed,
    but kept to avoid breaking the existing fixture.

    Args:
        session: A sync SQLAlchemy Session instance (unused).
    """
    AsyncModelFactory._session = session


def get_factory_session() -> Session:
    """Get the current factory session.

    Returns:
        The current SQLAlchemy Session instance.

    Raises:
        RuntimeError: If the factory session has not been set.
    """
    if AsyncModelFactory._session is None:
        message = "Factory session not set. Call set_factory_session() first."
        raise RuntimeError(message)
    return AsyncModelFactory._session
