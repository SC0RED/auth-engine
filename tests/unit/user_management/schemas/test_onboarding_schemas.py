"""Tests for onboarding schemas."""

from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.user_management.schemas.onboarding import (
    OnboardingRequest,
    OnboardingResponse,
)


class TestOnboardingRequest:
    """Tests for OnboardingRequest schema."""

    def test_create_request_valid_data_succeeds(self) -> None:
        request = OnboardingRequest(
            organization_name="New Organization",
            organization_type_id=uuid4(),
            tenant_type="SINGLE_FACILITY",
            subscription_tier="STARTER",
            facility_name="Headquarters",
            facility_type="office",
            address_line_1="123 Main St",
            city="Atlanta",
            state_province="GA",
            postal_code="30301",
            admin_email="admin@example.com",
            admin_name="Admin User",
            admin_username="admin_user",
        )

        assert request.organization_name == "New Organization"
        assert request.tenant_type == "SINGLE_FACILITY"
        assert request.facility_name == "Headquarters"
        assert request.admin_email == "admin@example.com"
        assert request.country == "US"
        assert request.contract_start is None
        assert request.contract_end is None
        assert request.address_line_2 is None
        assert request.settings is None

    def test_create_request_missing_organization_name_raises_validation_error(
        self,
    ) -> None:
        with pytest.raises(ValidationError):
            OnboardingRequest(
                organization_type_id=uuid4(),
                tenant_type="SINGLE_FACILITY",
                subscription_tier="STARTER",
                facility_name="Headquarters",
                facility_type="office",
                address_line_1="123 Main St",
                city="Atlanta",
                state_province="GA",
                postal_code="30301",
                admin_email="admin@example.com",
                admin_name="Admin User",
                admin_username="admin_user",
            )

    def test_create_request_missing_facility_fields_raises_validation_error(
        self,
    ) -> None:
        with pytest.raises(ValidationError):
            OnboardingRequest(
                organization_name="New Organization",
                organization_type_id=uuid4(),
                tenant_type="SINGLE_FACILITY",
                subscription_tier="STARTER",
                admin_email="admin@example.com",
                admin_name="Admin User",
                admin_username="admin_user",
            )

    def test_create_request_missing_admin_fields_raises_validation_error(
        self,
    ) -> None:
        with pytest.raises(ValidationError):
            OnboardingRequest(
                organization_name="New Organization",
                organization_type_id=uuid4(),
                tenant_type="SINGLE_FACILITY",
                subscription_tier="STARTER",
                facility_name="Headquarters",
                facility_type="office",
                address_line_1="123 Main St",
                city="Atlanta",
                state_province="GA",
                postal_code="30301",
            )

    def test_create_request_invalid_email_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OnboardingRequest(
                organization_name="New Organization",
                organization_type_id=uuid4(),
                tenant_type="SINGLE_FACILITY",
                subscription_tier="STARTER",
                facility_name="Headquarters",
                facility_type="office",
                address_line_1="123 Main St",
                city="Atlanta",
                state_province="GA",
                postal_code="30301",
                admin_email="not-an-email",
                admin_name="Admin User",
                admin_username="admin_user",
            )

    def test_create_request_default_country_is_us(self) -> None:
        request = OnboardingRequest(
            organization_name="New Organization",
            organization_type_id=uuid4(),
            tenant_type="SINGLE_FACILITY",
            subscription_tier="STARTER",
            facility_name="Headquarters",
            facility_type="office",
            address_line_1="123 Main St",
            city="Atlanta",
            state_province="GA",
            postal_code="30301",
            admin_email="admin@example.com",
            admin_name="Admin User",
            admin_username="admin_user",
        )

        assert request.country == "US"

    def test_create_request_with_optional_fields_succeeds(self) -> None:
        request = OnboardingRequest(
            organization_name="Enterprise Organization",
            organization_type_id=uuid4(),
            tenant_type="MULTI_FACILITY",
            subscription_tier="ENTERPRISE",
            contract_start=date(2026, 1, 1),
            contract_end=date(2027, 1, 1),
            facility_name="Headquarters",
            facility_type="office",
            address_line_1="123 Main St",
            address_line_2="Floor 5",
            city="Atlanta",
            state_province="GA",
            postal_code="30301",
            admin_email="admin@example.com",
            admin_name="Admin User",
            admin_username="admin_user",
            settings={"feature_x": True},
        )

        assert request.contract_start == date(2026, 1, 1)
        assert request.contract_end == date(2027, 1, 1)
        assert request.address_line_2 == "Floor 5"
        assert request.settings == {"feature_x": True}

    def test_create_request_empty_name_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OnboardingRequest(
                organization_name="",
                organization_type_id=uuid4(),
                tenant_type="SINGLE_FACILITY",
                subscription_tier="STARTER",
                facility_name="Headquarters",
                facility_type="office",
                address_line_1="123 Main St",
                city="Atlanta",
                state_province="GA",
                postal_code="30301",
                admin_email="admin@example.com",
                admin_name="Admin User",
                admin_username="admin_user",
            )


class TestOnboardingResponse:
    """Tests for OnboardingResponse schema."""

    def test_build_response_all_fields_present(self) -> None:
        organization_id = uuid4()
        facility_id = uuid4()
        admin_user_id = uuid4()
        admin_role_id = uuid4()
        viewer_role_id = uuid4()

        response = OnboardingResponse(
            organization_id=organization_id,
            facility_id=facility_id,
            admin_user_id=admin_user_id,
            admin_role_id=admin_role_id,
            viewer_role_id=viewer_role_id,
        )

        assert response.organization_id == organization_id
        assert response.facility_id == facility_id
        assert response.admin_user_id == admin_user_id
        assert response.admin_role_id == admin_role_id
        assert response.viewer_role_id == viewer_role_id

    def test_build_response_missing_field_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            OnboardingResponse(
                organization_id=uuid4(),
                facility_id=uuid4(),
            )
