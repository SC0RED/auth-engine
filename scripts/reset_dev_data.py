#!/usr/bin/env python3
"""Reset development environment: truncate all tables, wipe Cognito users, re-seed.

This script provides a clean slate for the development database and Cognito pool.
It removes ALL data and re-seeds from scratch.

Usage:
    uv run python scripts/reset_dev_data.py --confirm [--dry-run] [--cognito-user-pool-id <pool-id>]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

import boto3
import psycopg2
from seed_cognito import seed_cognito_users
from seed_data import (
    seed_organization_types,
    seed_roles,
    seed_screens,
    seed_test_facility,
    seed_test_organization,
    seed_test_users,
)
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.config import get_settings

REGION = "us-east-1"
SECRET_NAME = "app-development-db-credentials"
COGNITO_POOL_NAME = "app-development"

ALL_TABLES = [
    "audit_log",
    "role_permissions",
    "users",
    "roles",
    "facilities",
    "organization_relationships",
    "organizations",
    "organization_types",
    "screens",
]


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Reset development environment: truncate all tables, wipe Cognito, re-seed",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Required flag to confirm destructive reset (prevents accidental runs)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would happen without making changes",
    )
    parser.add_argument(
        "--cognito-user-pool-id",
        default=None,
        help="Cognito User Pool ID. Falls back to COGNITO_USER_POOL_ID env var.",
    )
    return parser.parse_args()


def get_cognito_pool_id(cognito_client: object) -> str:
    """Find the Cognito User Pool ID by name."""
    paginator = cognito_client.get_paginator("list_user_pools")
    for page in paginator.paginate(MaxResults=60):
        for pool in page["UserPools"]:
            if pool["Name"] == COGNITO_POOL_NAME:
                return pool["Id"]
    print(f"ERROR: Cognito pool '{COGNITO_POOL_NAME}' not found")
    sys.exit(1)


def get_database_url() -> str:
    """Build a psycopg2 connection string from Secrets Manager."""
    secrets_manager = boto3.client("secretsmanager", region_name=REGION)
    response = secrets_manager.get_secret_value(SecretId=SECRET_NAME)
    credentials = json.loads(response["SecretString"])
    return (
        f"host={credentials['host']} port={credentials['port']} "
        f"dbname={credentials['dbname']} user={credentials['username']} "
        f"password={credentials['password']}"
    )


def get_async_database_url() -> str:
    """Build an asyncpg connection string from Secrets Manager."""
    secrets_manager = boto3.client("secretsmanager", region_name=REGION)
    response = secrets_manager.get_secret_value(SecretId=SECRET_NAME)
    credentials = json.loads(response["SecretString"])
    return (
        f"postgresql+asyncpg://{credentials['username']}:{credentials['password']}"
        f"@{credentials['host']}:{credentials['port']}/{credentials['dbname']}"
    )


def delete_all_cognito_users(*, dry_run: bool = False) -> int:
    """Delete ALL users from the Cognito user pool."""
    print("\n=== Cognito Reset ===")
    cognito = boto3.client("cognito-idp", region_name=REGION)
    pool_id = get_cognito_pool_id(cognito)
    print(f"Pool: {pool_id}")

    deleted = 0
    paginator = cognito.get_paginator("list_users")
    for page in paginator.paginate(UserPoolId=pool_id):
        for user in page.get("Users", []):
            username = user["Username"]
            email = ""
            for attribute in user.get("Attributes", []):
                if attribute["Name"] == "email":
                    email = attribute["Value"]
            if dry_run:
                print(f"  [DRY RUN] Would delete: {email} ({username})")
            else:
                cognito.admin_delete_user(
                    UserPoolId=pool_id,
                    Username=username,
                )
                print(f"  Deleted: {email} ({username})")
            deleted += 1

    if deleted == 0:
        print("  No Cognito users found.")
    else:
        action = "Would delete" if dry_run else "Deleted"
        print(f"  {action} {deleted} Cognito user(s).")

    return deleted


def truncate_all_tables(*, dry_run: bool = False) -> None:
    """Truncate all tables with CASCADE."""
    print("\n=== Database Reset ===")

    connection_string = get_database_url()
    connection = psycopg2.connect(connection_string)
    connection.autocommit = False
    cursor = connection.cursor()

    try:
        table_list = ", ".join(ALL_TABLES)
        statement = f"TRUNCATE TABLE {table_list} CASCADE"

        if dry_run:
            print(f"  [DRY RUN] Would execute: {statement}")
            connection.rollback()
        else:
            cursor.execute(statement)
            connection.commit()
            print(f"  Truncated {len(ALL_TABLES)} tables: {table_list}")
    except Exception as error:
        connection.rollback()
        print(f"  ERROR: {error}")
        raise
    finally:
        cursor.close()
        connection.close()


async def reseed_data(
    user_pool_id: str,
    *,
    dry_run: bool = False,
) -> None:
    """Re-seed database and Cognito using existing seed functions."""
    print("\n=== Re-seeding ===")

    if dry_run:
        print("  [DRY RUN] Would seed: organization_types, screens")
        print("  [DRY RUN] Would seed: test organization, facility, roles, users")
        if user_pool_id:
            print("  [DRY RUN] Would seed: Cognito users")
        else:
            print("  [DRY RUN] Would skip Cognito (no pool ID provided)")
        return

    settings = get_settings()
    database_url = _build_async_database_url(settings)

    engine = create_async_engine(database_url, echo=False)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async with session_maker() as session:
        try:
            await seed_organization_types(session)
            await seed_screens(session)
            organization_id = await seed_test_organization(session)
            facility_id = await seed_test_facility(session, organization_id)
            role_ids = await seed_roles(session, organization_id)
            await seed_test_users(session, organization_id, role_ids, facility_id)
            await session.commit()

            if user_pool_id:
                print(f"\nCognito User Pool ID: {user_pool_id}")
                await seed_cognito_users(session, user_pool_id)
                await session.commit()
            else:
                print("\n  WARNING: No Cognito User Pool ID provided.")
                print("  Skipping Cognito user creation.")

        except Exception as error:
            await session.rollback()
            print(f"\nERROR during re-seed: {error}")
            raise
        finally:
            await engine.dispose()


def _build_async_database_url(settings: object) -> str:
    """Build asyncpg URL from settings or Secrets Manager."""
    if settings.database_url:
        return settings.database_url

    database_password = settings.database_password or os.getenv("DATABASE_PASSWORD", "")
    if database_password:
        return (
            f"postgresql+asyncpg://{settings.database_user}:{database_password}"
            f"@{settings.database_host}:{settings.database_port}"
            f"/{settings.database_name}"
        )

    return get_async_database_url()


def _validate_environment() -> None:
    """Refuse to run in production or demo environments."""
    settings = get_settings()
    if settings.environment in ("production", "demo"):
        print(
            f"ERROR: Cannot reset data in {settings.environment} environment. "
            "This script is for development and testing only."
        )
        sys.exit(1)

    if settings.environment == "testing":
        print("\n  WARNING: Running in TESTING environment.")
        print("  This will DESTROY ALL DATA and re-seed.")
        confirmation = input("Type 'yes' to continue: ")
        if confirmation.lower() != "yes":
            print("Aborted.")
            sys.exit(0)


def main() -> None:
    """Run the full reset: delete Cognito users, truncate tables, re-seed."""
    arguments = parse_arguments()

    print("=" * 60)
    print("App Development Environment Reset")
    print("=" * 60)

    if not arguments.confirm and not arguments.dry_run:
        print("\nERROR: Pass --confirm to execute the reset, or --dry-run to preview.")
        sys.exit(1)

    _validate_environment()

    if arguments.dry_run:
        print("MODE: DRY RUN (no changes will be made)")

    user_pool_id = arguments.cognito_user_pool_id or os.getenv("COGNITO_USER_POOL_ID", "")

    # Step 1: Delete all Cognito users
    cognito_deleted = delete_all_cognito_users(dry_run=arguments.dry_run)

    # Step 2: Truncate all database tables
    truncate_all_tables(dry_run=arguments.dry_run)

    # Step 3: Re-seed
    asyncio.run(reseed_data(user_pool_id, dry_run=arguments.dry_run))

    # Summary
    print("\n" + "=" * 60)
    action = "Would have reset" if arguments.dry_run else "Reset complete"
    print(action)
    print(f"  Cognito users deleted: {cognito_deleted}")
    print(f"  Tables truncated: {len(ALL_TABLES)}")
    print("  Re-seeded: organization_types, screens, organization, facility, roles, users")
    if user_pool_id:
        print("  Re-seeded: Cognito users")
    else:
        print("  Skipped: Cognito user re-seeding (no pool ID)")
    print("=" * 60)


if __name__ == "__main__":
    main()
