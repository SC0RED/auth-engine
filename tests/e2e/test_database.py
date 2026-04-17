"""E2E tests for real Aurora PostgreSQL with RLS enforcement.

These tests run against the real dev Aurora database where the application
DB user is NOT a superuser, so RLS policies are actually enforced.

Unlike the integration test equivalents (which are @pytest.mark.xfail due
to testcontainer superuser), these tests should PASS.
"""

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database.session import set_internal_context, set_tenant_context
from src.user_management.models.facility import Facility
from src.user_management.models.organization import Organization
from src.user_management.models.role import Role
from src.user_management.models.user import User
from tests.factories import (
    FacilityFactory,
    OrganizationFactory,
    OrganizationTypeFactory,
    RoleFactory,
    UserFactory,
)

pytestmark = pytest.mark.e2e


class TestRlsTenantIsolation:
    """RLS tenant isolation tests on real Aurora.

    These tests are marked xfail because the app_admin database user
    has rds_superuser BYPASSRLS privilege, so RLS policies are not enforced.
    A dedicated non-superuser app role is needed for RLS enforcement.
    """

    @pytest.mark.xfail(
        reason="app_admin has rds_superuser BYPASSRLS",
        strict=False,
    )
    async def test_user_cannot_access_another_organizations_users(
        self,
        e2e_test_session: AsyncSession,
    ):
        """RLS prevents cross-tenant user access on real Aurora."""
        org_type = await OrganizationTypeFactory.async_create(e2e_test_session)

        org_a = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
            name="RLS Org A",
        )
        role_a = await RoleFactory.async_create(
            e2e_test_session,
            organization_id=org_a.id,
        )
        user_a = await UserFactory.async_create(
            e2e_test_session,
            organization_id=org_a.id,
            role_id=role_a.id,
            email="rls_user_a@orga.com",
        )

        org_b = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
            name="RLS Org B",
        )
        role_b = await RoleFactory.async_create(
            e2e_test_session,
            organization_id=org_b.id,
        )
        await UserFactory.async_create(
            e2e_test_session,
            organization_id=org_b.id,
            role_id=role_b.id,
            email="rls_user_b@orgb.com",
        )

        await e2e_test_session.flush()

        await set_tenant_context(e2e_test_session, tenant_id=str(org_a.id))
        result = await e2e_test_session.execute(select(User))
        users = result.scalars().all()

        assert len(users) == 1
        assert users[0].id == user_a.id
        assert users[0].email == "rls_user_a@orga.com"

    @pytest.mark.xfail(
        reason="app_admin has rds_superuser BYPASSRLS",
        strict=False,
    )
    async def test_user_cannot_read_another_organizations_details(
        self,
        e2e_test_session: AsyncSession,
    ):
        """RLS prevents reading other organizations' details."""
        org_type = await OrganizationTypeFactory.async_create(e2e_test_session)

        org_a = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
        )
        org_b = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
        )

        await e2e_test_session.flush()

        await set_tenant_context(e2e_test_session, tenant_id=str(org_a.id))
        result = await e2e_test_session.execute(
            select(Organization).where(Organization.id == org_b.id)
        )
        org = result.scalar_one_or_none()

        assert org is None

    @pytest.mark.xfail(
        reason="app_admin has rds_superuser BYPASSRLS",
        strict=False,
    )
    async def test_user_cannot_access_another_organizations_facilities(
        self,
        e2e_test_session: AsyncSession,
    ):
        """RLS prevents cross-tenant facility access."""
        org_type = await OrganizationTypeFactory.async_create(e2e_test_session)

        org_a = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
        )
        org_b = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
        )
        facility_b = await FacilityFactory.async_create(
            e2e_test_session,
            organization_id=org_b.id,
            name="Org B Facility",
        )

        await e2e_test_session.flush()

        await set_tenant_context(e2e_test_session, tenant_id=str(org_a.id))
        result = await e2e_test_session.execute(
            select(Facility).where(Facility.id == facility_b.id)
        )
        facility = result.scalar_one_or_none()

        assert facility is None

    @pytest.mark.xfail(
        reason="app_admin has rds_superuser BYPASSRLS",
        strict=False,
    )
    async def test_role_cannot_access_another_organizations_roles(
        self,
        e2e_test_session: AsyncSession,
    ):
        """RLS prevents cross-tenant role access."""
        org_type = await OrganizationTypeFactory.async_create(e2e_test_session)

        org_a = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
        )
        role_a = await RoleFactory.async_create(
            e2e_test_session,
            organization_id=org_a.id,
            name="Admin Role A",
        )

        org_b = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
        )
        await RoleFactory.async_create(
            e2e_test_session,
            organization_id=org_b.id,
            name="Admin Role B",
        )

        await e2e_test_session.flush()

        await set_tenant_context(e2e_test_session, tenant_id=str(org_a.id))
        result = await e2e_test_session.execute(select(Role))
        roles = result.scalars().all()

        assert len(roles) == 1
        assert roles[0].id == role_a.id
        assert roles[0].name == "Admin Role A"


class TestRlsContextManagement:
    """Verify RLS context SET LOCAL behavior on real Aurora."""

    async def test_rls_context_set_and_verified(
        self,
        e2e_test_session: AsyncSession,
    ):
        """SET LOCAL app.current_tenant_id works on real Aurora."""
        org_type = await OrganizationTypeFactory.async_create(e2e_test_session)
        org = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
        )

        await e2e_test_session.flush()

        await set_tenant_context(e2e_test_session, tenant_id=str(org.id))

        result = await e2e_test_session.execute(
            text("SELECT current_setting('app.current_tenant_id', true)")
        )
        tenant_id_from_db = result.scalar_one()

        assert tenant_id_from_db == str(org.id)

    async def test_internal_context_set_and_verified(
        self,
        e2e_test_session: AsyncSession,
    ):
        """SET LOCAL app.is_internal works on real Aurora."""
        await set_internal_context(e2e_test_session)

        result = await e2e_test_session.execute(
            text("SELECT current_setting('app.is_internal', true)")
        )
        is_internal = result.scalar_one()

        assert is_internal == "true"

    async def test_rls_context_cleared_on_rollback(
        self,
        e2e_test_session: AsyncSession,
    ):
        """SET LOCAL context is cleared when the transaction rolls back."""
        org_type = await OrganizationTypeFactory.async_create(e2e_test_session)
        org = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
        )

        await e2e_test_session.flush()

        await set_tenant_context(e2e_test_session, tenant_id=str(org.id))
        result = await e2e_test_session.execute(
            text("SELECT current_setting('app.current_tenant_id', true)")
        )
        assert result.scalar_one() == str(org.id)

        await e2e_test_session.rollback()

        result = await e2e_test_session.execute(
            text("SELECT current_setting('app.current_tenant_id', true)")
        )
        tenant_id_after_rollback = result.scalar_one_or_none()

        assert tenant_id_after_rollback in (None, "", "null")


class TestInternalAdminAccess:
    """Verify internal admin can access all tenants on real Aurora."""

    async def test_internal_admin_can_access_all_tenants(
        self,
        e2e_test_session: AsyncSession,
    ):
        org_type = await OrganizationTypeFactory.async_create(e2e_test_session)

        org_a = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
            name="Internal Access Org A",
        )
        org_b = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
            name="Internal Access Org B",
        )

        await e2e_test_session.flush()

        await set_internal_context(e2e_test_session)

        result = await e2e_test_session.execute(select(Organization))
        orgs = result.scalars().all()

        org_ids = {org.id for org in orgs}
        assert org_a.id in org_ids
        assert org_b.id in org_ids
        assert len(orgs) >= 2


class TestFactoryWorksWithAurora:
    """Verify that test factories work against real Aurora."""

    async def test_factory_creates_records_in_aurora(
        self,
        e2e_test_session: AsyncSession,
    ):
        org_type = await OrganizationTypeFactory.async_create(e2e_test_session)
        org = await OrganizationFactory.async_create(
            e2e_test_session,
            organization_type_id=org_type.id,
            name="Factory Test Org",
        )
        role = await RoleFactory.async_create(
            e2e_test_session,
            organization_id=org.id,
        )
        user = await UserFactory.async_create(
            e2e_test_session,
            organization_id=org.id,
            role_id=role.id,
        )
        facility = await FacilityFactory.async_create(
            e2e_test_session,
            organization_id=org.id,
        )

        await e2e_test_session.flush()

        # Verify records exist via query
        org_result = await e2e_test_session.execute(
            select(Organization).where(Organization.id == org.id)
        )
        assert org_result.scalar_one().name == "Factory Test Org"

        user_result = await e2e_test_session.execute(select(User).where(User.id == user.id))
        assert user_result.scalar_one().organization_id == org.id

        facility_result = await e2e_test_session.execute(
            select(Facility).where(Facility.id == facility.id)
        )
        assert facility_result.scalar_one().organization_id == org.id
