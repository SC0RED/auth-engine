"""Seed database and Cognito with initial test data for local development.

Requires DATABASE_URL environment variable or individual DB settings.
Run with: uv run python scripts/seed_data.py

Optional: --cognito-user-pool-id <pool-id> to create Cognito users.
Falls back to COGNITO_USER_POOL_ID env var. Skips Cognito if neither set.

The migration (4e989b71ed20) already seeds:
- 7 organization types
- 7 screens (4 tenant, 3 internal)
- Platform Super Admin role with permissions

This script adds:
- 1 test organization with facility
- 4 roles with permissions (System Admin, Org Admin, Standard User, Read-Only)
- 4 test users (one per role)
- Cognito users with permanent passwords and custom attributes
"""

from __future__ import annotations

import argparse
import asyncio
import os
from typing import TYPE_CHECKING
from uuid import NAMESPACE_DNS, uuid4, uuid5

from seed_cognito import DEFAULT_TEST_PASSWORD, seed_cognito_users
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy_utils import Ltree

from src.config import get_settings
from src.user_management.models import (
    Organization,
    OrganizationType,
    Role,
    RolePermission,
    Screen,
    User,
)
from src.user_management.models.facility import Facility

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession


async def seed_organization_types(session: AsyncSession) -> None:
    """Seed organization types if missing (normally done by migration)."""
    print("\nSeeding organization types...")

    org_types = [
        ("hospital", "Hospital"),
        ("vendor", "Vendor"),
        ("pharmacy", "Pharmacy"),
        ("utility", "Utility"),
        ("education", "Education"),
        ("public_health", "Public Health"),
        ("emergency_management", "Emergency Management"),
    ]

    for code, name in org_types:
        result = await session.execute(
            select(OrganizationType).where(OrganizationType.code == code),
        )
        if result.scalar_one_or_none():
            print(f"  Already exists: {name}")
            continue

        org_type = OrganizationType(
            id=uuid5(NAMESPACE_DNS, code),
            code=code,
            name=name,
            is_active=True,
        )
        session.add(org_type)
        print(f"  + Created {name}")

    await session.flush()


async def seed_screens(session: AsyncSession) -> None:
    """Seed screen definitions if missing (normally done by migration)."""
    print("\nSeeding screens...")

    screens = [
        ("tenant_roles", "Roles", "Administration", False, 1),
        ("tenant_users", "Users", "Administration", False, 2),
        ("tenant_facilities", "Facilities", "Administration", False, 3),
        ("tenant_organization_profile", "Organization Profile", "Settings", False, 4),
        ("internal_roles", "Roles", "Platform Administration", True, 1),
        ("internal_users", "Users", "Platform Administration", True, 2),
        ("internal_organizations", "Organizations", "Platform Administration", True, 3),
    ]

    for code, name, module, is_internal, display_order in screens:
        result = await session.execute(
            select(Screen).where(Screen.code == code),
        )
        if result.scalar_one_or_none():
            print(f"  Already exists: {name} ({code})")
            continue

        screen = Screen(
            id=uuid5(NAMESPACE_DNS, code),
            code=code,
            name=name,
            module=module,
            is_internal=is_internal,
            is_active=True,
            display_order=display_order,
        )
        session.add(screen)
        print(f"  + Created {name} ({code})")

    await session.flush()


async def seed_test_organization(
    session: AsyncSession,
) -> UUID:
    """Seed a test organization with required fields."""
    print("\nSeeding test organization...")

    result = await session.execute(
        select(Organization).where(
            Organization.primary_contact_email == "admin@app.test",
        ),
    )
    existing = result.scalar_one_or_none()

    if existing:
        print("  Already exists: App Test Organization")
        return existing.id

    # Get the first organization type for the test org
    result = await session.execute(select(OrganizationType).limit(1))
    org_type = result.scalar_one_or_none()

    if not org_type:
        print("  ERROR: No organization types found. Run alembic upgrade head first.")
        raise RuntimeError("No organization types seeded by migration")

    org_id = uuid4()
    org = Organization(
        id=org_id,
        name="App Test Organization",
        organization_type_id=org_type.id,
        tenant_type="MULTI_FACILITY",
        path=Ltree(f"org_{str(org_id).replace('-', '_')}"),
        depth=0,
        status="active",
        is_active=True,
        subscription_tier="PROFESSIONAL",
        primary_contact_email="admin@app.test",
        billing_contact_email="billing@app.test",
    )
    session.add(org)
    await session.flush()
    print("  + Created App Test Organization")
    return org.id


async def seed_test_facility(
    session: AsyncSession,
    org_id: UUID,
) -> UUID:
    """Seed a test facility for the test organization."""
    print("\nSeeding test facility...")

    result = await session.execute(
        select(Facility).where(Facility.organization_id == org_id),
    )
    existing = result.scalar_one_or_none()

    if existing:
        print("  Already exists: App Test Facility")
        return existing.id

    facility_id = uuid4()
    facility = Facility(
        id=facility_id,
        name="App Test Facility",
        organization_id=org_id,
        facility_type="hospital",
        address_line_1="123 Test Street",
        city="San Francisco",
        state_province="CA",
        postal_code="94102",
        country="US",
        timezone="America/Los_Angeles",
        status="active",
        is_active=True,
    )
    session.add(facility)
    await session.flush()
    print("  + Created App Test Facility")
    return facility.id


async def seed_roles(
    session: AsyncSession,
    org_id: UUID,
) -> dict[str, UUID]:
    """Seed roles with screen permissions for the test organization."""
    print("\nSeeding roles...")

    # Get all tenant screens (not internal)
    result = await session.execute(
        select(Screen)
        .where(
            Screen.is_internal.is_(False),
        )
        .order_by(Screen.display_order),
    )
    tenant_screens = result.scalars().all()
    screen_ids = {s.code: s.id for s in tenant_screens}

    if not screen_ids:
        print("  ERROR: No tenant screens found. Run alembic upgrade head first.")
        raise RuntimeError("No screens seeded by migration")

    full_permissions = {
        code: {
            "view": True,
            "create": True,
            "edit": True,
            "delete": True,
        }
        for code in screen_ids
    }
    view_only_permissions = {
        code: {
            "view": True,
            "create": False,
            "edit": False,
            "delete": False,
        }
        for code in screen_ids
    }
    no_permissions = {
        "view": False,
        "create": False,
        "edit": False,
        "delete": False,
    }

    roles_config = [
        {
            "name": "System Administrator",
            "description": "Full system access",
            "is_system_role": True,
            "is_internal": True,
            "permissions": full_permissions,
        },
        {
            "name": "Organization Administrator",
            "description": "Organization-level administrator",
            "is_system_role": False,
            "is_internal": False,
            "permissions": full_permissions,
        },
        {
            "name": "Standard User",
            "description": "Standard user with limited access",
            "is_system_role": False,
            "is_internal": False,
            "permissions": view_only_permissions,
        },
        {
            "name": "Read-Only User",
            "description": "Read-only access to dashboards and reports",
            "is_system_role": False,
            "is_internal": False,
            "permissions": {
                "tenant_roles": no_permissions,
                "tenant_users": no_permissions,
                "tenant_facilities": {
                    "view": True,
                    "create": False,
                    "edit": False,
                    "delete": False,
                },
                "tenant_organization_profile": {
                    "view": True,
                    "create": False,
                    "edit": False,
                    "delete": False,
                },
            },
        },
    ]

    role_ids: dict[str, UUID] = {}
    for role_config in roles_config:
        is_internal = role_config.get("is_internal", False)
        role_org_id = None if is_internal else org_id

        if is_internal:
            result = await session.execute(
                select(Role).where(
                    Role.name == role_config["name"],
                    Role.organization_id.is_(None),
                ),
            )
        else:
            result = await session.execute(
                select(Role).where(
                    Role.name == role_config["name"],
                    Role.organization_id == org_id,
                ),
            )
        existing = result.scalar_one_or_none()

        if existing:
            print(f"  Already exists: {role_config['name']}")
            role_ids[role_config["name"]] = existing.id
            continue

        role = Role(
            id=uuid4(),
            organization_id=role_org_id,
            name=role_config["name"],
            description=role_config["description"],
            is_system_role=role_config["is_system_role"],
            is_internal=role_config.get("is_internal", False),
            is_active=True,
        )
        session.add(role)
        await session.flush()
        role_ids[role_config["name"]] = role.id

        for screen_code, perms in role_config["permissions"].items():
            if screen_code not in screen_ids:
                continue
            permission = RolePermission(
                id=uuid4(),
                role_id=role.id,
                screen_id=screen_ids[screen_code],
                can_view=perms["view"],
                can_create=perms["create"],
                can_edit=perms["edit"],
                can_delete=perms["delete"],
            )
            session.add(permission)

        print(f"  + Created {role_config['name']} with permissions")

    await session.flush()
    return role_ids


async def seed_test_users(
    session: AsyncSession,
    org_id: UUID,
    role_ids: dict[str, UUID],
    facility_id: UUID,
) -> None:
    """Seed test users matching the current User model schema."""
    print("\nSeeding test users...")

    users_config = [
        {
            "email": "admin@app.test",
            "username": "admin",
            "name": "System Administrator",
            "role": "System Administrator",
            "is_default_admin": True,
            "is_internal": True,
        },
        {
            "email": "orgadmin@app.test",
            "username": "orgadmin",
            "name": "Org Administrator",
            "role": "Organization Administrator",
            "is_default_admin": False,
            "is_internal": False,
        },
        {
            "email": "user@app.test",
            "username": "testuser",
            "name": "Standard User",
            "role": "Standard User",
            "is_default_admin": False,
            "is_internal": False,
        },
        {
            "email": "readonly@app.test",
            "username": "readonly",
            "name": "Read Only User",
            "role": "Read-Only User",
            "is_default_admin": False,
            "is_internal": False,
        },
    ]

    for user_config in users_config:
        result = await session.execute(
            select(User).where(User.email == user_config["email"]),
        )
        existing = result.scalar_one_or_none()

        if existing:
            print(f"  Already exists: {user_config['email']}")
            continue

        is_internal = user_config["is_internal"]
        user = User(
            id=uuid4(),
            email=user_config["email"],
            username=user_config["username"],
            name=user_config["name"],
            cognito_sub=f"seed-{user_config['username']}",
            organization_id=None if is_internal else org_id,
            role_id=role_ids[user_config["role"]],
            facility_access=[] if is_internal else [str(facility_id)],
            status="active",
            is_active=True,
            is_internal=is_internal,
            is_default_admin=user_config["is_default_admin"],
        )
        session.add(user)
        print(f"  + Created {user_config['email']}")

    await session.flush()


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments for the seed script."""
    parser = argparse.ArgumentParser(
        description="Seed App database and Cognito",
    )
    parser.add_argument(
        "--cognito-user-pool-id",
        default=None,
        help="Cognito User Pool ID. Falls back to COGNITO_USER_POOL_ID.",
    )
    return parser.parse_args()


def _validate_environment(settings: object) -> None:
    """Validate the environment is safe for seeding."""
    if settings.environment in ["production", "demo"]:
        message = (
            f"Seed script cannot run in {settings.environment} environment. "
            "This script is for development and testing only."
        )
        raise RuntimeError(message)

    if settings.environment == "testing":
        print("\n  WARNING: Running in TESTING environment")
        print("This will seed test data into the testing database.")
        confirmation = input("Type 'yes' to continue: ")
        if confirmation.lower() != "yes":
            print("Aborted.")
            raise SystemExit(0)


def _build_database_url(settings: object) -> str:
    """Build the database URL from settings or environment variables."""
    if settings.database_url:
        return settings.database_url

    db_pass = settings.database_password or os.getenv(
        "DATABASE_PASSWORD",
        "",
    )
    if not db_pass:
        message = "DATABASE_PASSWORD must be set"
        raise ValueError(message)

    return (
        f"postgresql+asyncpg://{settings.database_user}:{db_pass}"
        f"@{settings.database_host}:{settings.database_port}"
        f"/{settings.database_name}"
    )


async def main() -> None:
    """Run all seed operations."""
    print("=" * 60)
    print("App Database Seeding")
    print("=" * 60)

    arguments = parse_arguments()
    settings = get_settings()

    _validate_environment(settings)

    # Resolve Cognito user pool ID
    user_pool_id = arguments.cognito_user_pool_id or settings.cognito_user_pool_id or ""

    # Build database URL
    db_url = _build_database_url(settings)

    # Mask credentials in output
    if "@" in db_url:
        masked_url = db_url.split("@")[0].rsplit(":", 1)[0] + ":***@" + db_url.split("@")[1]
    else:
        masked_url = db_url
    print(f"Connecting to: {masked_url}\n")
    engine = create_async_engine(db_url, echo=False)
    async_session_maker = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    async with async_session_maker() as session:
        try:
            # Seed master data (idempotent - skips if already present)
            await seed_organization_types(session)
            await seed_screens(session)

            # Seed in order (respecting foreign key dependencies)
            org_id = await seed_test_organization(session)
            facility_id = await seed_test_facility(session, org_id)
            role_ids = await seed_roles(session, org_id)
            await seed_test_users(session, org_id, role_ids, facility_id)

            await session.commit()

            # Cognito (after DB commit so user IDs are finalized)
            if user_pool_id:
                print(f"\nCognito User Pool ID: {user_pool_id}")
                await seed_cognito_users(session, user_pool_id)
                await session.commit()
            else:
                print("\n  WARNING: No Cognito User Pool ID provided.")
                print("  Skipping Cognito user creation.")
                print("  Pass --cognito-user-pool-id or set COGNITO_USER_POOL_ID env var.")

            _print_summary(user_pool_id)

        except Exception as error:
            print(f"\nERROR during seeding: {error}")
            await session.rollback()
            raise
        finally:
            await engine.dispose()


def _print_summary(user_pool_id: str) -> None:
    """Print the seed completion summary."""
    print("\n" + "=" * 60)
    print("Database seeding completed successfully!")
    print("=" * 60)
    print("\nTest Users:")
    print("  - admin@app.test (System Administrator)")
    print("  - orgadmin@app.test (Organization Administrator)")
    print("  - user@app.test (Standard User)")
    print("  - readonly@app.test (Read-Only User)")

    if user_pool_id:
        print(f"\nDefault password for all test users: {DEFAULT_TEST_PASSWORD}")
        print("Cognito users created with permanent passwords.")
        print("cognito_sub values updated in the database.")
    else:
        print("\nNote: Users have placeholder cognito_sub values.")
        print("Real Cognito users must be created separately.")

    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
