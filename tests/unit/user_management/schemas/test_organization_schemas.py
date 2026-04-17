"""Tests for organization schemas."""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.user_management.schemas.organization import (
    ManagementConfigResponse,
    ManagementConfigUpdate,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationStatusUpdate,
    OrganizationUpdate,
)


class TestOrganizationCreate:
    """Tests for OrganizationCreate schema."""

    def test_create_organization_valid_data_succeeds(self) -> None:
        organization = OrganizationCreate(
            name="Test Organization",
            organization_type_id=uuid4(),
            tenant_type="SINGLE_FACILITY",
            subscription_tier="STARTER",
            primary_contact_email="admin@example.com",
        )

        assert organization.name == "Test Organization"
        assert organization.tenant_type == "SINGLE_FACILITY"
        assert organization.subscription_tier == "STARTER"
        assert organization.primary_contact_email == "admin@example.com"
        assert organization.parent_id is None
        assert organization.billing_contact_email is None
        assert organization.contract_start is None
        assert organization.contract_end is None
        assert organization.settings is None

    def test_create_organization_missing_name_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OrganizationCreate(
                organization_type_id=uuid4(),
                tenant_type="SINGLE_FACILITY",
                subscription_tier="STARTER",
                primary_contact_email="admin@example.com",
            )

    def test_create_organization_missing_type_id_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OrganizationCreate(
                name="Test Organization",
                tenant_type="SINGLE_FACILITY",
                subscription_tier="STARTER",
                primary_contact_email="admin@example.com",
            )

    def test_create_organization_missing_tenant_type_raises_validation_error(
        self,
    ) -> None:
        with pytest.raises(ValidationError):
            OrganizationCreate(
                name="Test Organization",
                organization_type_id=uuid4(),
                subscription_tier="STARTER",
                primary_contact_email="admin@example.com",
            )

    def test_create_organization_empty_name_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OrganizationCreate(
                name="",
                organization_type_id=uuid4(),
                tenant_type="SINGLE_FACILITY",
                subscription_tier="STARTER",
                primary_contact_email="admin@example.com",
            )

    def test_create_organization_with_optional_fields_succeeds(self) -> None:
        parent_id = uuid4()
        organization = OrganizationCreate(
            name="Child Organization",
            organization_type_id=uuid4(),
            tenant_type="MULTI_FACILITY",
            subscription_tier="ENTERPRISE",
            primary_contact_email="admin@example.com",
            parent_id=parent_id,
            billing_contact_email="billing@example.com",
            contract_start=date(2026, 1, 1),
            contract_end=date(2027, 1, 1),
            settings={"timezone": "US/Eastern"},
        )

        assert organization.parent_id == parent_id
        assert organization.billing_contact_email == "billing@example.com"
        assert organization.contract_start == date(2026, 1, 1)
        assert organization.contract_end == date(2027, 1, 1)
        assert organization.settings == {"timezone": "US/Eastern"}


class TestOrganizationUpdate:
    """Tests for OrganizationUpdate schema."""

    def test_update_organization_partial_fields_succeeds(self) -> None:
        update = OrganizationUpdate(name="Updated Name")

        assert update.name == "Updated Name"
        assert update.billing_contact_email is None
        assert update.primary_contact_email is None
        assert update.subscription_tier is None
        assert update.contract_start is None
        assert update.contract_end is None
        assert update.settings is None
        assert update.allow_platform_admin_access is None

    def test_update_organization_all_fields_succeeds(self) -> None:
        update = OrganizationUpdate(
            name="Full Update",
            billing_contact_email="billing@example.com",
            primary_contact_email="primary@example.com",
            subscription_tier="ENTERPRISE",
            contract_start=date(2026, 6, 1),
            contract_end=date(2027, 6, 1),
            settings={"feature": True},
            allow_platform_admin_access=True,
        )

        assert update.name == "Full Update"
        assert update.billing_contact_email == "billing@example.com"
        assert update.primary_contact_email == "primary@example.com"
        assert update.subscription_tier == "ENTERPRISE"
        assert update.contract_start == date(2026, 6, 1)
        assert update.contract_end == date(2027, 6, 1)
        assert update.settings == {"feature": True}
        assert update.allow_platform_admin_access is True

    def test_update_organization_empty_body_succeeds(self) -> None:
        update = OrganizationUpdate()

        assert update.name is None

    def test_update_organization_empty_name_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OrganizationUpdate(name="")


class TestOrganizationResponse:
    """Tests for OrganizationResponse schema."""

    def test_build_response_from_attributes_succeeds(self) -> None:
        organization_id = uuid4()
        type_id = uuid4()
        now = datetime.now(UTC)

        class FakeOrganization:
            id = organization_id
            name = "Test Organization"
            organization_type_id = type_id
            tenant_type = "SINGLE_FACILITY"
            parent_id = None
            path = "test_org_abc12345"
            depth = 0
            status = "active"
            is_active = True
            allow_platform_admin_access = False
            can_manage_child_roles = None
            can_manage_child_users = None
            can_view_child_dashboard = None
            can_receive_child_alerts = None
            settings = None
            subscription_tier = "STARTER"
            contract_start = None
            contract_end = None
            billing_contact_email = None
            primary_contact_email = "admin@example.com"
            onboarded_by = None
            onboarded_at = None
            created_at = now
            updated_at = now

        response = OrganizationResponse.model_validate(FakeOrganization())

        assert response.id == organization_id
        assert response.name == "Test Organization"
        assert response.organization_type_id == type_id
        assert response.path == "test_org_abc12345"
        assert response.depth == 0

    def test_build_response_all_fields_present(self) -> None:
        organization_id = uuid4()
        type_id = uuid4()
        onboarded_by_id = uuid4()
        now = datetime.now(UTC)

        response = OrganizationResponse(
            id=organization_id,
            name="Full Organization",
            organization_type_id=type_id,
            tenant_type="MULTI_FACILITY",
            parent_id=uuid4(),
            path="full_org_def67890",
            depth=1,
            status="active",
            is_active=True,
            allow_platform_admin_access=True,
            can_manage_child_roles=True,
            can_manage_child_users=False,
            can_view_child_dashboard=True,
            can_receive_child_alerts=False,
            settings={"key": "value"},
            subscription_tier="ENTERPRISE",
            contract_start=date(2026, 1, 1),
            contract_end=date(2027, 1, 1),
            billing_contact_email="billing@example.com",
            primary_contact_email="admin@example.com",
            onboarded_by=onboarded_by_id,
            onboarded_at=now,
            created_at=now,
            updated_at=now,
        )

        assert response.id == organization_id
        assert response.can_manage_child_roles is True
        assert response.can_manage_child_users is False
        assert response.onboarded_by == onboarded_by_id
        assert response.billing_contact_email == "billing@example.com"
        assert response.settings == {"key": "value"}


class TestOrganizationStatusUpdate:
    """Tests for OrganizationStatusUpdate schema."""

    def test_update_status_valid_value_succeeds(self) -> None:
        status_update = OrganizationStatusUpdate(status="suspended")

        assert status_update.status == "suspended"

    def test_update_status_missing_value_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OrganizationStatusUpdate()

    def test_update_status_empty_value_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OrganizationStatusUpdate(status="")


class TestManagementConfigResponse:
    """Tests for ManagementConfigResponse schema."""

    def test_build_config_response_all_fields_succeeds(self) -> None:
        organization_id = uuid4()

        response = ManagementConfigResponse(
            organization_id=organization_id,
            can_manage_child_roles=True,
            can_manage_child_users=False,
            can_view_child_dashboard=True,
            can_receive_child_alerts=False,
        )

        assert response.organization_id == organization_id
        assert response.can_manage_child_roles is True
        assert response.can_manage_child_users is False
        assert response.can_view_child_dashboard is True
        assert response.can_receive_child_alerts is False

    def test_build_config_response_defaults_to_none(self) -> None:
        organization_id = uuid4()

        response = ManagementConfigResponse(organization_id=organization_id)

        assert response.can_manage_child_roles is None
        assert response.can_manage_child_users is None
        assert response.can_view_child_dashboard is None
        assert response.can_receive_child_alerts is None


class TestManagementConfigUpdate:
    """Tests for ManagementConfigUpdate schema."""

    def test_update_config_partial_fields_succeeds(self) -> None:
        update = ManagementConfigUpdate(can_manage_child_roles=True)

        assert update.can_manage_child_roles is True
        assert update.can_manage_child_users is None
        assert update.can_view_child_dashboard is None
        assert update.can_receive_child_alerts is None

    def test_update_config_all_fields_succeeds(self) -> None:
        update = ManagementConfigUpdate(
            can_manage_child_roles=True,
            can_manage_child_users=True,
            can_view_child_dashboard=False,
            can_receive_child_alerts=True,
        )

        assert update.can_manage_child_roles is True
        assert update.can_manage_child_users is True
        assert update.can_view_child_dashboard is False
        assert update.can_receive_child_alerts is True

    def test_update_config_empty_body_succeeds(self) -> None:
        update = ManagementConfigUpdate()

        assert update.can_manage_child_roles is None
