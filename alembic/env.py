"""Alembic environment configuration for async SQLAlchemy.

Supports both online (connected to database) and offline (SQL generation)
migration modes. Uses asyncpg for async database connections.

Migration naming convention:
    {4-digit sequence}_{module_code}_{description}.py
    Module codes: um (user_management: 0001-0049)
"""

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from src.config import get_settings
from src.database.models.base import Base

# Import all models here so Alembic can detect them for autogenerate.
from src.user_management.models import (  # noqa: F401
    AuditLog,
    Facility,
    Organization,
    OrganizationRelationship,
    OrganizationType,
    Role,
    RolePermission,
    Screen,
    User,
)

# Alembic Config object
config = context.config

# Set up Python logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Target metadata for autogenerate
target_metadata = Base.metadata


def get_database_url() -> str:
    """Get database URL from application settings.

    Checks DATABASE_URL environment variable first (set by migration handler in Lambda),
    then falls back to building from individual settings for local development.
    """
    # Check if DATABASE_URL is set (by migration handler in Lambda)
    database_url_env = os.getenv("DATABASE_URL", "")
    if database_url_env:
        return database_url_env

    settings = get_settings()
    if settings.database_url:
        return settings.database_url

    # Build URL from individual settings for local development
    db_pass = settings.database_password or os.getenv("DATABASE_PASSWORD", "")
    if not db_pass:
        msg = "DATABASE_PASSWORD must be set for local development"
        raise ValueError(msg)

    return (
        f"postgresql+asyncpg://{settings.database_user}:{db_pass}"
        f"@{settings.database_host}:{settings.database_port}/{settings.database_name}"
    )


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    Generates SQL scripts without connecting to the database.
    """
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    """Run migrations with a database connection."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode with async engine."""
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_database_url()

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
