"""Tests for facility schemas."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.user_management.schemas.facility import (
    FacilityCreate,
    FacilityResponse,
    FacilityUpdate,
)


class TestFacilityCreate:
    """Tests for FacilityCreate schema."""

    def test_create_facility_valid_data_succeeds(self) -> None:
        facility = FacilityCreate(
            name="Main Hospital",
            organization_id=uuid4(),
            facility_type="acute_care",
            address_line_1="123 Main St",
            city="Atlanta",
            state_province="GA",
            postal_code="30301",
        )

        assert facility.name == "Main Hospital"
        assert facility.facility_type == "acute_care"
        assert facility.address_line_1 == "123 Main St"
        assert facility.city == "Atlanta"
        assert facility.state_province == "GA"
        assert facility.postal_code == "30301"

    def test_create_facility_missing_name_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            FacilityCreate(
                organization_id=uuid4(),
                facility_type="acute_care",
                address_line_1="123 Main St",
                city="Atlanta",
                state_province="GA",
                postal_code="30301",
            )

    def test_create_facility_missing_organization_id_raises_validation_error(
        self,
    ) -> None:
        with pytest.raises(ValidationError):
            FacilityCreate(
                name="Main Hospital",
                facility_type="acute_care",
                address_line_1="123 Main St",
                city="Atlanta",
                state_province="GA",
                postal_code="30301",
            )

    def test_create_facility_missing_city_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            FacilityCreate(
                name="Main Hospital",
                organization_id=uuid4(),
                facility_type="acute_care",
                address_line_1="123 Main St",
                state_province="GA",
                postal_code="30301",
            )

    def test_create_facility_default_country_is_us(self) -> None:
        facility = FacilityCreate(
            name="Main Hospital",
            organization_id=uuid4(),
            facility_type="acute_care",
            address_line_1="123 Main St",
            city="Atlanta",
            state_province="GA",
            postal_code="30301",
        )

        assert facility.country == "US"

    def test_create_facility_custom_country_overrides_default(self) -> None:
        facility = FacilityCreate(
            name="London Office",
            organization_id=uuid4(),
            facility_type="office",
            address_line_1="10 Downing St",
            city="London",
            state_province="England",
            postal_code="SW1A",
            country="GB",
        )

        assert facility.country == "GB"

    def test_create_facility_empty_name_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            FacilityCreate(
                name="",
                organization_id=uuid4(),
                facility_type="acute_care",
                address_line_1="123 Main St",
                city="Atlanta",
                state_province="GA",
                postal_code="30301",
            )

    def test_create_facility_with_optional_fields_succeeds(self) -> None:
        facility = FacilityCreate(
            name="Branch Office",
            organization_id=uuid4(),
            facility_type="office",
            address_line_1="456 Oak Ave",
            address_line_2="Suite 200",
            city="Dallas",
            state_province="TX",
            postal_code="75201",
            country="US",
            timezone="America/Chicago",
            attributes={"bed_count": 100},
        )

        assert facility.address_line_2 == "Suite 200"
        assert facility.timezone == "America/Chicago"
        assert facility.attributes == {"bed_count": 100}


class TestFacilityUpdate:
    """Tests for FacilityUpdate schema."""

    def test_update_facility_partial_fields_succeeds(self) -> None:
        update = FacilityUpdate(name="Updated Hospital")

        assert update.name == "Updated Hospital"
        assert update.facility_type is None
        assert update.address_line_1 is None
        assert update.city is None
        assert update.state_province is None
        assert update.postal_code is None
        assert update.country is None
        assert update.timezone is None
        assert update.attributes is None

    def test_update_facility_all_optional_fields_succeeds(self) -> None:
        update = FacilityUpdate(
            name="Updated Name",
            facility_type="clinic",
            address_line_1="789 New St",
            address_line_2="Floor 3",
            city="Miami",
            state_province="FL",
            postal_code="33101",
            country="US",
            timezone="America/New_York",
            attributes={"parking": True},
        )

        assert update.name == "Updated Name"
        assert update.facility_type == "clinic"
        assert update.city == "Miami"
        assert update.attributes == {"parking": True}

    def test_update_facility_empty_body_succeeds(self) -> None:
        update = FacilityUpdate()

        assert update.name is None
        assert update.facility_type is None

    def test_update_facility_empty_name_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            FacilityUpdate(name="")


class TestFacilityResponse:
    """Tests for FacilityResponse schema."""

    def test_build_response_from_attributes_succeeds(self) -> None:
        facility_id = uuid4()
        org_id = uuid4()
        now = datetime.now(UTC)

        class FakeFacility:
            pass

        fake = FakeFacility()
        fake.id = facility_id
        fake.name = "Main Hospital"
        fake.organization_id = org_id
        fake.facility_type = "acute_care"
        fake.address_line_1 = "123 Main St"
        fake.address_line_2 = None
        fake.city = "Atlanta"
        fake.county = None
        fake.state_province = "GA"
        fake.postal_code = "30301"
        fake.country = "US"
        fake.latitude = Decimal("33.748997")
        fake.longitude = Decimal("-84.387985")
        fake.is_geocoded = True
        fake.timezone = "America/New_York"
        fake.status = "active"
        fake.is_active = True
        fake.attributes = None
        fake.created_at = now
        fake.updated_at = now

        response = FacilityResponse.model_validate(fake)

        assert response.id == facility_id
        assert response.name == "Main Hospital"
        assert response.organization_id == org_id
        assert response.is_geocoded is True
        assert response.latitude == Decimal("33.748997")
        assert response.longitude == Decimal("-84.387985")

    def test_build_response_all_fields_present(self) -> None:
        facility_id = uuid4()
        organization_id = uuid4()
        now = datetime.now(UTC)

        response = FacilityResponse(
            id=facility_id,
            name="Full Facility",
            organization_id=organization_id,
            facility_type="acute_care",
            address_line_1="123 Main St",
            address_line_2="Suite 100",
            city="Atlanta",
            county="Fulton",
            state_province="GA",
            postal_code="30301",
            country="US",
            latitude=Decimal("33.748997"),
            longitude=Decimal("-84.387985"),
            is_geocoded=True,
            timezone="America/New_York",
            status="active",
            is_active=True,
            attributes={"bed_count": 250},
            created_at=now,
            updated_at=now,
        )

        assert response.id == facility_id
        assert response.address_line_2 == "Suite 100"
        assert response.county == "Fulton"
        assert response.timezone == "America/New_York"
        assert response.attributes == {"bed_count": 250}
        assert response.status == "active"
        assert response.is_active is True
        assert response.created_at == now
        assert response.updated_at == now
