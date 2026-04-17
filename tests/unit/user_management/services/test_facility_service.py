"""Tests for facility service."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.exceptions import NotFoundError, ValidationError
from src.user_management.error_codes import FACILITY_LAST_ACTIVE
from src.user_management.services.facility_service import FacilityService

GEOCODE_HIGH_CONFIDENCE_RESPONSE = {
    "Results": [
        {
            "Relevance": 0.95,
            "Place": {
                "Geometry": {"Point": [-84.387985, 33.748997]},
                "SubRegion": "Fulton County",
            },
        }
    ]
}


def _make_facility(**overrides) -> MagicMock:
    """Build a mock Facility model."""
    facility = MagicMock()
    defaults = {
        "id": uuid4(),
        "name": "Test Facility",
        "organization_id": uuid4(),
        "facility_type": "clinic",
        "address_line_1": "123 Main St",
        "address_line_2": None,
        "city": "Atlanta",
        "state_province": "GA",
        "postal_code": "30301",
        "country": "US",
        "latitude": None,
        "longitude": None,
        "is_geocoded": False,
        "county": None,
        "status": "active",
        "is_active": True,
        "timezone": None,
        "attributes": None,
    }
    defaults.update(overrides)
    for key, value in defaults.items():
        setattr(facility, key, value)
    return facility


def _make_session() -> AsyncMock:
    """Build a mock async session."""
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.execute = AsyncMock()
    return session


def _make_settings() -> MagicMock:
    """Build mock settings with geocoding configuration."""
    settings = MagicMock()
    settings.geocode_place_index_name = "test-index"
    settings.geocode_confidence_threshold = 0.8
    return settings


def _make_create_data() -> MagicMock:
    """Build a FacilityCreate-like data object."""
    data = MagicMock()
    data.name = "Test Facility"
    data.organization_id = uuid4()
    data.facility_type = "clinic"
    data.address_line_1 = "123 Main St"
    data.address_line_2 = None
    data.city = "Atlanta"
    data.state_province = "GA"
    data.postal_code = "30301"
    data.country = "US"
    data.timezone = None
    data.attributes = None
    return data


class TestCreateFacilityOrganizationValidation:
    """Tests for facility creation with organization validation."""

    @pytest.mark.asyncio
    @patch("src.user_management.services.facility_service.publish_event")
    async def test_create_facility_nonexistent_org_raises_not_found_error(
        self,
        mock_publish_event,
    ) -> None:
        session = _make_session()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        service = FacilityService(session=session)
        data = _make_create_data()

        with pytest.raises(NotFoundError, match="Organization"):
            await service.create_facility(data)

        mock_publish_event.assert_not_called()


class TestCreateFacility:
    """Tests for create_facility method."""

    @pytest.mark.asyncio
    @patch(
        "src.user_management.services.facility_service.publish_event",
    )
    @patch("src.user_management.services.facility_service.get_settings")
    @patch("src.user_management.services.facility_service.asyncio")
    async def test_create_facility_with_geocoding_stores_coordinates(
        self,
        mock_asyncio,
        mock_get_settings,
        mock_publish_event,
    ) -> None:
        mock_get_settings.return_value = _make_settings()
        mock_asyncio.to_thread = AsyncMock(return_value=GEOCODE_HIGH_CONFIDENCE_RESPONSE)
        session = _make_session()
        location_client = MagicMock()
        service = FacilityService(session=session, location_client=location_client)
        data = _make_create_data()

        created_facility = await service.create_facility(data)

        assert created_facility.latitude == Decimal("33.748997")
        assert created_facility.longitude == Decimal("-84.387985")
        assert created_facility.is_geocoded is True
        assert created_facility.county == "Fulton County"
        mock_publish_event.assert_called_once()

    @pytest.mark.asyncio
    @patch(
        "src.user_management.services.facility_service.publish_event",
    )
    @patch("src.user_management.services.facility_service.get_settings")
    @patch("src.user_management.services.facility_service.asyncio")
    async def test_create_facility_geocoding_failure_sets_not_geocoded(
        self,
        mock_asyncio,
        mock_get_settings,
        mock_publish_event,
    ) -> None:
        mock_get_settings.return_value = _make_settings()
        mock_asyncio.to_thread = AsyncMock(side_effect=OSError("AWS Location Service unavailable"))
        session = _make_session()
        location_client = MagicMock()
        service = FacilityService(session=session, location_client=location_client)
        data = _make_create_data()

        created_facility = await service.create_facility(data)

        assert created_facility.is_geocoded is False
        assert created_facility.latitude is None
        assert created_facility.longitude is None
        mock_publish_event.assert_called_once()

    @pytest.mark.asyncio
    @patch(
        "src.user_management.services.facility_service.publish_event",
    )
    async def test_create_facility_no_location_client_skips_geocoding(
        self,
        mock_publish_event,
    ) -> None:
        session = _make_session()
        service = FacilityService(session=session, location_client=None)
        data = _make_create_data()

        created_facility = await service.create_facility(data)

        assert created_facility.is_geocoded is False


class TestGetFacility:
    """Tests for get_facility method."""

    @pytest.mark.asyncio
    async def test_get_facility_not_found_raises_not_found_error(self) -> None:
        session = _make_session()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        service = FacilityService(session=session)

        with pytest.raises(NotFoundError, match="Facility"):
            await service.get_facility(uuid4())

    @pytest.mark.asyncio
    async def test_returns_facility_when_organization_matches(self) -> None:
        org_id = uuid4()
        facility = _make_facility(organization_id=org_id)
        session = _make_session()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = facility
        session.execute = AsyncMock(return_value=mock_result)

        service = FacilityService(session=session)

        result = await service.get_facility(facility.id, organization_id=org_id)

        assert result.id == facility.id

    @pytest.mark.asyncio
    async def test_raises_not_found_when_organization_mismatches(self) -> None:
        wrong_org_id = uuid4()
        session = _make_session()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        service = FacilityService(session=session)

        with pytest.raises(NotFoundError, match="Facility"):
            await service.get_facility(uuid4(), organization_id=wrong_org_id)


class TestUpdateFacility:
    """Tests for update_facility method."""

    @pytest.mark.asyncio
    @patch(
        "src.user_management.services.facility_service.publish_event",
    )
    @patch("src.user_management.services.facility_service.get_settings")
    @patch("src.user_management.services.facility_service.asyncio")
    async def test_update_facility_address_triggers_re_geocode(
        self,
        mock_asyncio,
        mock_get_settings,
        mock_publish_event,
    ) -> None:
        mock_get_settings.return_value = _make_settings()
        mock_asyncio.to_thread = AsyncMock(return_value=GEOCODE_HIGH_CONFIDENCE_RESPONSE)

        facility_id = uuid4()
        existing_facility = _make_facility(id=facility_id)

        session = _make_session()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = existing_facility
        session.execute = AsyncMock(return_value=mock_result)

        location_client = MagicMock()
        service = FacilityService(session=session, location_client=location_client)

        update_data = MagicMock()
        update_data.model_dump.return_value = {
            "address_line_1": "456 New Ave",
        }

        await service.update_facility(facility_id, update_data)

        assert existing_facility.latitude == Decimal("33.748997")
        assert existing_facility.longitude == Decimal("-84.387985")
        assert existing_facility.is_geocoded is True
        mock_asyncio.to_thread.assert_awaited_once()

    @pytest.mark.asyncio
    @patch(
        "src.user_management.services.facility_service.publish_event",
    )
    @patch("src.user_management.services.facility_service.get_settings")
    @patch("src.user_management.services.facility_service.asyncio")
    async def test_update_facility_address_geocode_failure_clears_coordinates(
        self,
        mock_asyncio,
        mock_get_settings,
        _mock_publish_event,
    ) -> None:
        mock_get_settings.return_value = _make_settings()
        mock_asyncio.to_thread = AsyncMock(side_effect=OSError("geocode error"))

        facility_id = uuid4()
        existing_facility = _make_facility(
            id=facility_id,
            latitude=Decimal("33.0"),
            longitude=Decimal("-84.0"),
            is_geocoded=True,
            county="Old County",
        )

        session = _make_session()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = existing_facility
        session.execute = AsyncMock(return_value=mock_result)

        location_client = MagicMock()
        service = FacilityService(session=session, location_client=location_client)

        update_data = MagicMock()
        update_data.model_dump.return_value = {
            "address_line_1": "789 Different St",
        }

        await service.update_facility(facility_id, update_data)

        assert existing_facility.latitude is None
        assert existing_facility.longitude is None
        assert existing_facility.county is None
        assert existing_facility.is_geocoded is False


class TestListFacilities:
    """Tests for list_facilities method."""

    @pytest.mark.asyncio
    async def test_list_facilities_with_filters_returns_results(self) -> None:
        facilities = [_make_facility()]
        session = AsyncMock()

        with patch(
            "src.user_management.services.facility_service.paginate_query",
            new_callable=AsyncMock,
        ) as mock_paginate:
            mock_paginate.return_value = (facilities, 1)
            service = FacilityService(session=session)

            result_facilities, total = await service.list_facilities(
                organization_id=uuid4(),
                status="active",
                page=1,
                page_size=20,
            )

        assert result_facilities == facilities
        assert total == 1
        mock_paginate.assert_awaited_once()


class TestGeocodeAddress:
    """Tests for _geocode_address internal method."""

    @pytest.mark.asyncio
    @patch("src.user_management.services.facility_service.get_settings")
    @patch("src.user_management.services.facility_service.asyncio")
    async def test_geocode_empty_results_returns_none(
        self,
        mock_asyncio,
        mock_get_settings,
    ) -> None:
        mock_get_settings.return_value = _make_settings()
        mock_asyncio.to_thread = AsyncMock(return_value={"Results": []})

        facility = _make_facility()
        location_client = MagicMock()
        session = _make_session()
        service = FacilityService(session=session, location_client=location_client)

        result = await service._geocode_address(facility)

        assert result is None

    @pytest.mark.asyncio
    @patch("src.user_management.services.facility_service.get_settings")
    @patch("src.user_management.services.facility_service.asyncio")
    async def test_geocode_low_confidence_returns_none(
        self,
        mock_asyncio,
        mock_get_settings,
    ) -> None:
        mock_get_settings.return_value = _make_settings()
        low_confidence_response = {
            "Results": [
                {
                    "Relevance": 0.3,
                    "Place": {
                        "Geometry": {"Point": [-84.0, 33.0]},
                        "SubRegion": "Some County",
                    },
                }
            ]
        }
        mock_asyncio.to_thread = AsyncMock(return_value=low_confidence_response)

        facility = _make_facility()
        location_client = MagicMock()
        session = _make_session()
        service = FacilityService(session=session, location_client=location_client)

        result = await service._geocode_address(facility)

        assert result is None

    @pytest.mark.asyncio
    @patch("src.user_management.services.facility_service.get_settings")
    @patch("src.user_management.services.facility_service.asyncio")
    async def test_geocode_missing_coordinates_returns_none(
        self,
        mock_asyncio,
        mock_get_settings,
    ) -> None:
        mock_get_settings.return_value = _make_settings()
        bad_response = {
            "Results": [
                {
                    "Relevance": 0.95,
                    "Place": {
                        "Geometry": {"Point": []},
                    },
                }
            ]
        }
        mock_asyncio.to_thread = AsyncMock(return_value=bad_response)

        facility = _make_facility()
        location_client = MagicMock()
        session = _make_session()
        service = FacilityService(session=session, location_client=location_client)

        result = await service._geocode_address(facility)

        assert result is None


class TestBuildAddressText:
    """Tests for _build_address_text internal method."""

    def test_build_address_text_with_address_line_2(self) -> None:
        session = _make_session()
        service = FacilityService(session=session)
        facility = _make_facility(address_line_2="Suite 200")

        result = service._build_address_text(facility)

        assert "Suite 200" in result
        assert "123 Main St" in result


class TestDeactivateFacility:
    """Tests for deactivate_facility method."""

    @pytest.mark.asyncio
    @patch(
        "src.user_management.services.facility_service.publish_event",
    )
    async def test_deactivate_facility_last_active_raises_validation_error(
        self,
        mock_publish_event,
    ) -> None:
        facility_id = uuid4()
        org_id = uuid4()
        existing_facility = _make_facility(
            id=facility_id,
            organization_id=org_id,
        )

        session = _make_session()
        mock_result_facility = MagicMock()
        mock_result_facility.scalar_one_or_none.return_value = existing_facility

        mock_result_count = MagicMock()
        mock_result_count.scalar_one.return_value = 1

        session.execute = AsyncMock(side_effect=[mock_result_facility, mock_result_count])

        service = FacilityService(session=session)

        with pytest.raises(ValidationError) as exc_info:
            await service.deactivate_facility(facility_id)

        assert exc_info.value.error_code == FACILITY_LAST_ACTIVE

    @pytest.mark.asyncio
    @patch(
        "src.user_management.services.facility_service.publish_event",
    )
    async def test_deactivate_facility_non_last_succeeds(
        self,
        mock_publish_event,
    ) -> None:
        facility_id = uuid4()
        org_id = uuid4()
        existing_facility = _make_facility(
            id=facility_id,
            organization_id=org_id,
        )

        session = _make_session()
        mock_result_facility = MagicMock()
        mock_result_facility.scalar_one_or_none.return_value = existing_facility

        mock_result_count = MagicMock()
        mock_result_count.scalar_one.return_value = 3

        session.execute = AsyncMock(side_effect=[mock_result_facility, mock_result_count])

        service = FacilityService(session=session)

        await service.deactivate_facility(facility_id)

        assert existing_facility.status == "inactive"
        assert existing_facility.is_active is False
        mock_publish_event.assert_called_once_with(
            "FacilityDeactivated",
            {
                "facility_id": str(facility_id),
                "organization_id": str(org_id),
                "status": "inactive",
            },
        )
