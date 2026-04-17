"""Lambda handler for running Alembic database migrations.

This handler is invoked by the deployment pipeline to run migrations
before or after CDK stack deployments. It supports upgrade and downgrade
commands for forward migrations and rollbacks.

Usage (Lambda event):
    {"command": "upgrade", "revision": "head"}
    {"command": "downgrade", "revision": "-1"}
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from src.config import get_settings
from src.database.engine import get_database_url, read_database_secret
from src.logging import get_logger, setup_logging

if TYPE_CHECKING:
    from src.types import LambdaContext, LambdaEvent

setup_logging()
logger = get_logger(__name__)


_PROVISION_APP_USER_SQL = """\
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_user') THEN
    CREATE ROLE app_user WITH LOGIN;
  END IF;
END $$;
"""

_GRANT_PERMISSIONS_SQL = """\
GRANT CONNECT ON DATABASE app TO app_user;
GRANT USAGE ON SCHEMA public TO app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_user;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE ON SEQUENCES TO app_user;
"""


def create_app_user() -> None:
    """Create or update the app_user restricted database role.

    Reads the app user password from Secrets Manager and provisions
    the role with DML-only permissions (no BYPASSRLS). This ensures
    RLS policies are enforced for runtime connections.

    Skips silently if APP_DATABASE_SECRET_ARN is not set (local dev).
    """
    app_secret_arn = os.environ.get("APP_DATABASE_SECRET_ARN")
    if not app_secret_arn:
        logger.info("APP_DATABASE_SECRET_ARN not set, skipping app user provisioning")
        return

    settings = get_settings()
    app_credentials = read_database_secret(app_secret_arn, settings.aws_region)
    app_password = app_credentials["password"]

    admin_url = get_database_url(settings).replace("+asyncpg", "+psycopg")

    engine = create_engine(admin_url)
    with engine.connect() as connection:
        # Create role if not exists
        connection.execute(text(_PROVISION_APP_USER_SQL))

        # Set password (always update to match the secret).
        # ALTER ROLE ... WITH PASSWORD requires a literal — psycopg v3
        # does not support parameterized DDL. The password is from
        # Secrets Manager (trusted), escaped to prevent SQL injection.
        escaped_password = app_password.replace("'", "''")
        connection.execute(
            text(f"ALTER ROLE app_user WITH PASSWORD '{escaped_password}'"),
        )

        # Grant permissions
        for raw_statement in _GRANT_PERMISSIONS_SQL.strip().split(";"):
            cleaned = raw_statement.strip()
            if cleaned:
                connection.execute(text(cleaned))

        connection.commit()

    engine.dispose()
    logger.info("App user app_user provisioned successfully")


def build_alembic_config() -> Config:
    """Build Alembic configuration with the current database URL.

    Sets DATABASE_URL environment variable so alembic/env.py can use it,
    then configures Alembic with proper paths for Lambda execution.

    Returns:
        Configured Alembic Config object.
    """
    settings = get_settings()
    database_url = get_database_url(settings)

    # Set DATABASE_URL environment variable for alembic/env.py
    # This allows env.py to work in both Lambda (using Secrets Manager via this handler)
    # and local development (using DATABASE_PASSWORD directly)
    os.environ["DATABASE_URL"] = database_url

    # Alembic requires a sync URL for offline migrations
    sync_url = database_url.replace("+asyncpg", "+psycopg")

    # Find alembic.ini relative to this file
    current_dir = Path(__file__).parent.parent.parent  # Navigate to repo root
    alembic_ini_path = current_dir / "alembic.ini"

    alembic_config = Config(str(alembic_ini_path))
    alembic_config.set_main_option("sqlalchemy.url", sync_url)
    alembic_config.set_main_option("script_location", str(current_dir / "alembic"))

    return alembic_config


def handle_migration(event: LambdaEvent, _context: LambdaContext) -> dict[str, str]:
    """Run Alembic migration commands.

    Args:
        event: Lambda event with command and optional revision.
        _context: Lambda context object (unused but required by Lambda).

    Returns:
        Dictionary with migration result status and details.
    """
    migration_command = str(event.get("command", "upgrade"))
    revision = str(event.get("revision", "head"))

    logger.info(
        "Starting database migration",
        extra={"command": migration_command, "revision": revision},
    )

    alembic_config = build_alembic_config()

    if migration_command == "upgrade":
        command.upgrade(alembic_config, revision)
        create_app_user()
    elif migration_command == "downgrade":
        command.downgrade(alembic_config, revision)
    elif migration_command == "current":
        command.current(alembic_config)
    else:
        error_message = f"Unknown migration command: {migration_command}"
        raise ValueError(error_message)

    logger.info(
        "Database migration completed",
        extra={"command": migration_command, "revision": revision},
    )

    return {
        "status": "success",
        "command": migration_command,
        "revision": revision,
    }
