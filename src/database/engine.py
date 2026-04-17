"""Database engine and session management for Aurora PostgreSQL.

This module provides async SQLAlchemy engine creation and session management.
In Lambda, credentials are read from Secrets Manager. For local development,
direct credentials from config are used.

Usage:
    from src.database.engine import create_database_engine, create_session_factory

    engine = create_database_engine(settings)
    session_factory = create_session_factory(engine)
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, cast

import boto3
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.logging import get_logger

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

    from src.config import Settings

logger = get_logger(__name__)


def read_database_secret(secret_arn: str, region: str) -> dict[str, str]:
    """Read database credentials from AWS Secrets Manager.

    Args:
        secret_arn: ARN of the secret containing database credentials.
        region: AWS region where the secret is stored.

    Returns:
        Dictionary with username and password keys.
    """
    session = boto3.Session(region_name=region)
    client = cast("Any", session.client("secretsmanager"))
    response: dict[str, str] = client.get_secret_value(SecretId=secret_arn)
    return json.loads(response["SecretString"])


def get_database_url(settings: Settings) -> str:
    """Build the async database connection URL.

    When database_secret_arn is set, credentials are read from Secrets Manager.
    Otherwise, direct credentials from settings are used (local development).

    Args:
        settings: Application settings.

    Returns:
        PostgreSQL async connection URL.
    """
    if settings.database_secret_arn:
        credentials = read_database_secret(
            secret_arn=settings.database_secret_arn,
            region=settings.aws_region,
        )
        username = credentials["username"]
        password = credentials["password"]
        host = credentials.get("host", settings.database_host)
        port = credentials.get("port", str(settings.database_port))
        database = credentials.get("dbname", settings.database_name)
    else:
        username = settings.database_user
        password = settings.database_password
        host = settings.database_host
        port = str(settings.database_port)
        database = settings.database_name

    return f"postgresql+asyncpg://{username}:{password}@{host}:{port}/{database}"


def create_database_engine(settings: Settings) -> AsyncEngine:
    """Create an async SQLAlchemy engine for Aurora PostgreSQL.

    Args:
        settings: Application settings with database configuration.

    Returns:
        Configured async engine.
    """
    url = get_database_url(settings)

    ssl_required = bool(settings.database_secret_arn)

    connect_args: dict[str, object] = {}
    if ssl_required:
        connect_args["ssl"] = True

    engine = create_async_engine(
        url,
        pool_size=settings.database_connection_pool_size,
        max_overflow=settings.database_connection_max_overflow,
        pool_pre_ping=True,
        connect_args=connect_args,
    )

    logger.info(
        "Database engine created",
        extra={
            "host": settings.database_host,
            "database": settings.database_name,
            "pool_size": settings.database_connection_pool_size,
            "ssl": ssl_required,
        },
    )

    return engine


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the engine.

    Args:
        engine: Async SQLAlchemy engine.

    Returns:
        Async session factory for creating database sessions.
    """
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
