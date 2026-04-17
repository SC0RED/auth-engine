"""Test data seeding script for manual testing scenarios.

Creates organizations, facilities, and users for comprehensive manual testing.

Usage:
    uv run python scripts/seed_test_data.py --environment development

Requirements:
    - Database connection configured in .env
    - AWS credentials for Cognito access
    - SES sandbox verified emails (for testing environment)
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from uuid import uuid4

import boto3
from botocore.exceptions import ClientError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import get_settings
from src.user_management.models import (
    Facility,
    Organization,
    OrganizationType,
    Role,
    RolePermission,
    Screen,
    User,
)

MIN_FACILITIES_FOR_CUSTOM_ROLE = 2
MIN_FACILITIES_FOR_EXTRA_USER = 3


class TestDataSeeder:
    """Seeds test data for manual testing scenarios."""

    def __init__(self, environment: str):
        """Initialize seeder with environment configuration."""
        self.environment = environment
        self.settings = get_settings()
        self.cognito_client = boto3.client("cognito-idp", region_name=self.settings.aws_region)
        self.user_pool_id = os.getenv("COGNITO_USER_POOL_ID")

        if not self.user_pool_id:
            raise ValueError("COGNITO_USER_POOL_ID environment variable is required")

    async def seed_all(self, session: AsyncSession):
        """Seed all test data."""
        print("🌱 Starting test data seeding...")
        print(f"Environment: {self.environment}")
        print(f"Database: {self.settings.database_name}")
        print()

        # Get master data
        org_types = await self._get_organization_types(session)
        await self._get_screens(session)

        print("✅ Master data loaded")
        print()

        # Create test organizations
        hospital_a = await self._create_hospital_a(session, org_types)
        hospital_b = await self._create_hospital_b(session, org_types)
        vendor_a = await self._create_vendor_a(session, org_types)

        await session.commit()
        print()
        print("🎉 Test data seeding complete!")
        print()
        print("=" * 60)
        print("CREATED TEST DATA SUMMARY")
        print("=" * 60)
        self._print_summary(hospital_a, hospital_b, vendor_a)

    async def _get_organization_types(self, session: AsyncSession) -> dict:
        """Get organization types from database."""
        result = await session.execute(select(OrganizationType))
        org_types = {ot.code: ot for ot in result.scalars().all()}

        if not org_types:
            raise ValueError("No organization types found. Run seed migrations first.")

        return org_types

    async def _get_screens(self, session: AsyncSession) -> dict:
        """Get screens from database."""
        result = await session.execute(select(Screen))
        screens = {s.code: s for s in result.scalars().all()}

        if not screens:
            raise ValueError("No screens found. Run seed migrations first.")

        return screens

    async def _create_hospital_a(
        self,
        session: AsyncSession,
        org_types: dict,
    ) -> dict:
        """Create Hospital A - Multi-facility hospital system with 3 facilities."""
        print("Creating Hospital A (Multi-facility)...")

        # Create organization
        org = Organization(
            id=uuid4(),
            name="Memorial Hospital System",
            organization_type_id=org_types["hospital"].id,
            tenant_type="MULTI_FACILITY",
            status="active",
            is_active=True,
            allow_platform_admin_access=False,
            subscription_tier="DESIGN_PARTNER",
            primary_contact_email="admin@memorial.example.com",
            path=f"root.{uuid4().hex[:8]}",
            depth=0,
        )
        session.add(org)
        await session.flush()

        # Create 3 facilities
        facilities = [
            {
                "name": "Memorial Main Campus",
                "facility_type": "acute_care",
                "address_line_1": "123 Hospital Dr",
                "city": "Atlanta",
                "state_province": "GA",
                "postal_code": "30303",
                "latitude": 33.7490,
                "longitude": -84.3880,
            },
            {
                "name": "Memorial North Campus",
                "facility_type": "acute_care",
                "address_line_1": "456 Medical Pkwy",
                "city": "Atlanta",
                "state_province": "GA",
                "postal_code": "30318",
                "latitude": 33.8100,
                "longitude": -84.4000,
            },
            {
                "name": "Memorial South Campus",
                "facility_type": "acute_care",
                "address_line_1": "789 Care Ave",
                "city": "Atlanta",
                "state_province": "GA",
                "postal_code": "30331",
                "latitude": 33.7200,
                "longitude": -84.4500,
            },
        ]

        facility_objects = []
        for fac_data in facilities:
            facility = Facility(
                id=uuid4(),
                organization_id=org.id,
                name=fac_data["name"],
                facility_type=fac_data["facility_type"],
                address_line_1=fac_data["address_line_1"],
                city=fac_data["city"],
                state_province=fac_data["state_province"],
                postal_code=fac_data["postal_code"],
                country="US",
                latitude=fac_data["latitude"],
                longitude=fac_data["longitude"],
                is_geocoded=True,
                status="active",
                is_active=True,
            )
            session.add(facility)
            facility_objects.append(facility)

        await session.flush()

        # Create system roles
        tenant_admin_role, viewer_role = await self._create_system_roles(session, org)

        # Create custom role
        nurse_manager_role = await self._create_custom_role(
            session,
            org,
            "Nurse Manager",
            "Can manage users and view facilities",
        )

        # Create users
        users = await self._create_org_users(
            session,
            org,
            facility_objects,
            tenant_admin_role,
            viewer_role,
            nurse_manager_role,
        )

        print("✅ Created Hospital A:")
        print(f"   - Organization: {org.name}")
        print(f"   - Facilities: {len(facility_objects)}")
        print("   - Roles: 3 (TENANT_ADMIN, VIEWER, Nurse Manager)")
        print(f"   - Users: {len(users)}")

        return {
            "organization": org,
            "facilities": facility_objects,
            "roles": [tenant_admin_role, viewer_role, nurse_manager_role],
            "users": users,
        }

    async def _create_hospital_b(
        self,
        session: AsyncSession,
        org_types: dict,
    ) -> dict:
        """Create Hospital B - Single-facility hospital."""
        print("Creating Hospital B (Single-facility)...")

        # Create organization
        org = Organization(
            id=uuid4(),
            name="City General Hospital",
            organization_type_id=org_types["hospital"].id,
            tenant_type="SINGLE_FACILITY",
            status="active",
            is_active=True,
            allow_platform_admin_access=True,  # Consent granted
            subscription_tier="PROFESSIONAL",
            primary_contact_email="admin@citygeneral.example.com",
            path=f"root.{uuid4().hex[:8]}",
            depth=0,
        )
        session.add(org)
        await session.flush()

        # Create 1 facility
        facility = Facility(
            id=uuid4(),
            organization_id=org.id,
            name="City General Hospital",
            facility_type="acute_care",
            address_line_1="100 Main St",
            city="Boston",
            state_province="MA",
            postal_code="02101",
            country="US",
            latitude=42.3601,
            longitude=-71.0589,
            is_geocoded=True,
            status="active",
            is_active=True,
        )
        session.add(facility)
        await session.flush()

        # Create system roles
        tenant_admin_role, viewer_role = await self._create_system_roles(session, org)

        # Create users (fewer for single facility)
        users = await self._create_org_users(
            session,
            org,
            [facility],
            tenant_admin_role,
            viewer_role,
            None,  # No custom role
        )

        print("✅ Created Hospital B:")
        print(f"   - Organization: {org.name}")
        print("   - Facilities: 1")
        print("   - Roles: 2 (TENANT_ADMIN, VIEWER)")
        print(f"   - Users: {len(users)}")

        return {
            "organization": org,
            "facilities": [facility],
            "roles": [tenant_admin_role, viewer_role],
            "users": users,
        }

    async def _create_vendor_a(
        self,
        session: AsyncSession,
        org_types: dict,
    ) -> dict:
        """Create Vendor A - Medical supplies vendor with 2 facilities."""
        print("Creating Vendor A...")

        # Create organization
        org = Organization(
            id=uuid4(),
            name="MedSupply Corp",
            organization_type_id=org_types["vendor"].id,
            tenant_type="MULTI_FACILITY",
            status="active",
            is_active=True,
            allow_platform_admin_access=False,
            subscription_tier="STARTER",
            primary_contact_email="admin@medsupply.example.com",
            path=f"root.{uuid4().hex[:8]}",
            depth=0,
        )
        session.add(org)
        await session.flush()

        # Create 2 facilities (warehouses)
        facilities = [
            {
                "name": "MedSupply East Warehouse",
                "facility_type": "warehouse",
                "address_line_1": "500 Industrial Blvd",
                "city": "Newark",
                "state_province": "NJ",
                "postal_code": "07102",
                "latitude": 40.7357,
                "longitude": -74.1724,
            },
            {
                "name": "MedSupply West Warehouse",
                "facility_type": "warehouse",
                "address_line_1": "700 Commerce Way",
                "city": "Los Angeles",
                "state_province": "CA",
                "postal_code": "90012",
                "latitude": 34.0522,
                "longitude": -118.2437,
            },
        ]

        facility_objects = []
        for fac_data in facilities:
            facility = Facility(
                id=uuid4(),
                organization_id=org.id,
                name=fac_data["name"],
                facility_type=fac_data["facility_type"],
                address_line_1=fac_data["address_line_1"],
                city=fac_data["city"],
                state_province=fac_data["state_province"],
                postal_code=fac_data["postal_code"],
                country="US",
                latitude=fac_data["latitude"],
                longitude=fac_data["longitude"],
                is_geocoded=True,
                status="active",
                is_active=True,
            )
            session.add(facility)
            facility_objects.append(facility)

        await session.flush()

        # Create system roles
        tenant_admin_role, viewer_role = await self._create_system_roles(session, org)

        # Create users
        users = await self._create_org_users(
            session,
            org,
            facility_objects,
            tenant_admin_role,
            viewer_role,
            None,
        )

        print("✅ Created Vendor A:")
        print(f"   - Organization: {org.name}")
        print(f"   - Facilities: {len(facility_objects)}")
        print("   - Roles: 2 (TENANT_ADMIN, VIEWER)")
        print(f"   - Users: {len(users)}")

        return {
            "organization": org,
            "facilities": facility_objects,
            "roles": [tenant_admin_role, viewer_role],
            "users": users,
        }

    async def _create_system_roles(
        self,
        session: AsyncSession,
        org: Organization,
    ) -> tuple[Role, Role]:
        """Create TENANT_ADMIN and VIEWER system roles for an organization."""
        # Get tenant screens
        result = await session.execute(select(Screen).where(Screen.is_internal.is_(False)))
        tenant_screens = result.scalars().all()

        # Create TENANT_ADMIN role with full permissions
        tenant_admin = Role(
            id=uuid4(),
            name="TENANT_ADMIN",
            description="Full administrative access to organization",
            organization_id=org.id,
            is_system_role=True,
            is_internal=False,
            status="active",
            is_active=True,
        )
        session.add(tenant_admin)
        await session.flush()

        # Add full permissions for TENANT_ADMIN
        for screen in tenant_screens:
            permission = RolePermission(
                id=uuid4(),
                role_id=tenant_admin.id,
                screen_id=screen.id,
                can_view=True,
                can_create=True,
                can_edit=True,
                can_delete=True,
            )
            session.add(permission)

        # Create VIEWER role with read-only permissions
        viewer = Role(
            id=uuid4(),
            name="VIEWER",
            description="Read-only access to organization data",
            organization_id=org.id,
            is_system_role=True,
            is_internal=False,
            status="active",
            is_active=True,
        )
        session.add(viewer)
        await session.flush()

        # Add view-only permissions for VIEWER
        for screen in tenant_screens:
            permission = RolePermission(
                id=uuid4(),
                role_id=viewer.id,
                screen_id=screen.id,
                can_view=True,
                can_create=False,
                can_edit=False,
                can_delete=False,
            )
            session.add(permission)

        await session.flush()
        return tenant_admin, viewer

    async def _create_custom_role(
        self,
        session: AsyncSession,
        org: Organization,
        name: str,
        description: str,
    ) -> Role:
        """Create a custom role with specific permissions."""
        # Get tenant screens
        result = await session.execute(select(Screen).where(Screen.is_internal.is_(False)))
        screens = {s.code: s for s in result.scalars().all()}

        # Create role
        role = Role(
            id=uuid4(),
            name=name,
            description=description,
            organization_id=org.id,
            is_system_role=False,
            is_internal=False,
            status="active",
            is_active=True,
        )
        session.add(role)
        await session.flush()

        # Add permissions (Nurse Manager example: manage users, view facilities)
        permissions = [
            {
                "screen": "tenant_users",
                "can_view": True,
                "can_create": True,
                "can_edit": True,
                "can_delete": False,
            },
            {
                "screen": "tenant_facilities",
                "can_view": True,
                "can_create": False,
                "can_edit": False,
                "can_delete": False,
            },
        ]

        for perm_data in permissions:
            if perm_data["screen"] in screens:
                permission = RolePermission(
                    id=uuid4(),
                    role_id=role.id,
                    screen_id=screens[perm_data["screen"]].id,
                    can_view=perm_data["can_view"],
                    can_create=perm_data["can_create"],
                    can_edit=perm_data["can_edit"],
                    can_delete=perm_data["can_delete"],
                )
                session.add(permission)

        await session.flush()
        return role

    async def _create_org_users(
        self,
        session: AsyncSession,
        org: Organization,
        facilities: list[Facility],
        tenant_admin_role: Role,
        viewer_role: Role,
        custom_role: Role | None,
    ) -> list[dict]:
        """Create users for an organization."""
        org_slug = org.name.lower().replace(" ", "")
        users = []

        # 1. TENANT_ADMIN user (full facility access)
        admin_email = org.primary_contact_email
        admin_username = f"admin.{org_slug}"
        admin_user = await self._create_user(
            session,
            org,
            tenant_admin_role,
            admin_email,
            admin_username,
            f"{org.name} Admin",
            "Chief Administrator",
            [],  # Empty list = all facility access for TENANT_ADMIN
            is_default_admin=True,
        )
        users.append(admin_user)

        # 2. VIEWER user (all facilities)
        viewer_email = f"viewer@{org_slug}.example.com"
        viewer_username = f"viewer.{org_slug}"
        viewer_user = await self._create_user(
            session,
            org,
            viewer_role,
            viewer_email,
            viewer_username,
            f"{org.name} Viewer",
            "Data Analyst",
            [f.id for f in facilities],
        )
        users.append(viewer_user)

        # 3. Custom role users (if custom role exists)
        if custom_role and len(facilities) >= MIN_FACILITIES_FOR_CUSTOM_ROLE:
            # User restricted to first 2 facilities
            custom_email = f"nurse@{org_slug}.example.com"
            custom_username = f"nurse.{org_slug}"
            custom_user = await self._create_user(
                session,
                org,
                custom_role,
                custom_email,
                custom_username,
                f"{org.name} Nurse",
                "Nurse Manager",
                [facilities[0].id, facilities[1].id],  # First 2 facilities only
            )
            users.append(custom_user)

        # 4. Another custom role user (if enough facilities)
        if custom_role and len(facilities) >= MIN_FACILITIES_FOR_EXTRA_USER:
            custom2_email = f"staff@{org_slug}.example.com"
            custom2_username = f"staff.{org_slug}"
            custom2_user = await self._create_user(
                session,
                org,
                custom_role,
                custom2_email,
                custom2_username,
                f"{org.name} Staff",
                "Clinical Staff",
                [facilities[0].id],  # First facility only
            )
            users.append(custom2_user)

        await session.flush()
        return users

    async def _create_user(
        self,
        session: AsyncSession,
        org: Organization,
        role: Role,
        email: str,
        username: str,
        name: str,
        title: str,
        facility_access: list,
        *,
        is_default_admin: bool = False,
    ) -> dict:
        """Create a user in both Cognito and PostgreSQL."""
        # Create Cognito user
        temp_password = "TempPass123!"
        cognito_sub = await self._create_cognito_user(email, temp_password)

        # Create PostgreSQL user
        user = User(
            id=uuid4(),
            username=username,
            email=email,
            cognito_sub=cognito_sub,
            auth_provider="native",
            name=name,
            title=title,
            organization_id=org.id,
            role_id=role.id,
            facility_access=facility_access if facility_access else None,
            status="active",
            is_active=True,
            is_internal=False,
            force_password_change=True,
            is_default_admin=is_default_admin,
        )
        session.add(user)
        await session.flush()

        return {
            "user": user,
            "email": email,
            "username": username,
            "temp_password": temp_password,
            "role": role.name,
        }

    async def _create_cognito_user(self, email: str, temp_password: str) -> str:
        """Create user in Cognito and return cognito_sub.

        ⚠️ MANUAL STEP REQUIRED if Cognito access not available:
        - This will fail if AWS credentials are not configured
        - Alternative: Skip Cognito creation and use mock cognito_sub
        """
        try:
            response = self.cognito_client.admin_create_user(
                UserPoolId=self.user_pool_id,
                Username=email,
                UserAttributes=[
                    {"Name": "email", "Value": email},
                    {"Name": "email_verified", "Value": "true"},
                ],
                TemporaryPassword=temp_password,
                MessageAction="SUPPRESS",  # Don't send email (we'll handle it)
            )
            return response["User"]["Username"]
        except ClientError as e:
            print(f"⚠️  WARNING: Could not create Cognito user for {email}: {e}")
            print("   Using mock cognito_sub. User will need manual Cognito creation.")
            # Return mock cognito_sub for development
            return f"mock-cognito-{uuid4()}"

    def _print_org_details(self, label: str, org_data: dict) -> None:
        """Print details for a single organization."""
        print(label)
        print("-" * 60)
        print(f"Organization ID: {org_data['organization'].id}")
        print(f"Facilities: {len(org_data['facilities'])}")
        for fac in org_data["facilities"]:
            print(f"  - {fac.name} ({fac.city}, {fac.state_province})")
        print(f"Roles: {len(org_data['roles'])}")
        for role in org_data["roles"]:
            print(f"  - {role.name}")
        print(f"Users: {len(org_data['users'])}")
        for user_data in org_data["users"]:
            print(f"  - {user_data['username']} ({user_data['role']})")
            print(f"    Email: {user_data['email']}")
            print(f"    Temp Password: {user_data['temp_password']}")
        print()

    def _print_summary(self, hospital_a: dict, hospital_b: dict, vendor_a: dict):
        """Print summary of created test data."""
        print()
        self._print_org_details("HOSPITAL A - Memorial Hospital System", hospital_a)
        self._print_org_details("HOSPITAL B - City General Hospital", hospital_b)
        self._print_org_details("VENDOR A - MedSupply Corp", vendor_a)

        print("=" * 60)
        print("SUMMARY")
        print("=" * 60)
        total_orgs = 3
        total_facilities = (
            len(hospital_a["facilities"])
            + len(hospital_b["facilities"])
            + len(vendor_a["facilities"])
        )
        total_users = len(hospital_a["users"]) + len(hospital_b["users"]) + len(vendor_a["users"])
        print(f"Organizations: {total_orgs}")
        print(f"Facilities: {total_facilities}")
        print(f"Users: {total_users}")
        print()
        print("⚠️  NEXT STEPS:")
        print("1. Verify Cognito users were created (check AWS Console)")
        print("2. Users can login with temporary passwords (TempPass123!)")
        print("3. Users will be forced to change password on first login")
        print("4. Use these credentials for manual testing")
        print()


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Seed test data for manual testing")
    parser.add_argument(
        "--environment",
        choices=["development", "testing", "demo"],
        required=True,
        help="Target environment",
    )
    parser.add_argument(
        "--skip-cognito",
        action="store_true",
        help="Skip Cognito user creation (use mock cognito_sub)",
    )
    args = parser.parse_args()

    # Set environment
    os.environ["ENVIRONMENT"] = args.environment

    # Get settings
    settings = get_settings()

    # Create engine
    engine = create_async_engine(settings.database_url)

    # Create seeder
    seeder = TestDataSeeder(args.environment)

    # Seed data
    async with engine.begin() as conn:
        session = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            await seeder.seed_all(session)
        except Exception as e:
            print(f"❌ Error seeding data: {e}")
            raise
        finally:
            await session.close()

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
