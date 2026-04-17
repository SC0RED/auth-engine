"""Tests for geocoding service."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.exceptions import ExternalServiceError
from src.user_management.services.geocoding_service import (
    GeocodingResult,
    GeocodingService,
)


def _make_location_response(
    relevance: float = 0.95,
    longitude: float = -73.935242,
    latitude: float = 40.730610,
    sub_region: str | None = "New York County",
) -> dict:
    """Build a mock Location Service response."""
    return {
        "Results": [
            {
                "Relevance": relevance,
                "Place": {
                    "Geometry": {"Point": [longitude, latitude]},
                    "SubRegion": sub_region,
                },
            }
        ]
    }


def _make_empty_response() -> dict:
    """Build a Location Service response with no results."""
    return {"Results": []}


class TestGeocodeAddress:
    """Tests for geocode_address method."""

    @pytest.mark.asyncio
    async def test_geocode_address_valid_returns_result(self) -> None:
        client = MagicMock()
        response = _make_location_response(
            relevance=0.95,
            longitude=-73.935242,
            latitude=40.730610,
            sub_region="New York County",
        )

        with patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread:
            mock_to_thread.return_value = response
            service = GeocodingService(
                place_index_name="test-index",
                confidence_threshold=0.8,
                client=client,
            )

            result = await service.geocode_address("123 Main St, New York, NY")

        assert result is not None
        assert isinstance(result, GeocodingResult)
        assert result.latitude == Decimal("40.73061")
        assert result.longitude == Decimal("-73.935242")
        assert result.county == "New York County"
        assert result.confidence == 0.95

    @pytest.mark.asyncio
    async def test_geocode_address_low_confidence_returns_none(self) -> None:
        client = MagicMock()
        response = _make_location_response(relevance=0.3)

        with patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread:
            mock_to_thread.return_value = response
            service = GeocodingService(
                place_index_name="test-index",
                confidence_threshold=0.8,
                client=client,
            )

            result = await service.geocode_address("vague address")

        assert result is None

    @pytest.mark.asyncio
    async def test_geocode_address_no_results_returns_none(self) -> None:
        client = MagicMock()
        response = _make_empty_response()

        with patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread:
            mock_to_thread.return_value = response
            service = GeocodingService(
                place_index_name="test-index",
                confidence_threshold=0.8,
                client=client,
            )

            result = await service.geocode_address("nonexistent address")

        assert result is None

    @pytest.mark.asyncio
    async def test_geocode_address_service_error_raises_external_service_error(
        self,
    ) -> None:
        client = MagicMock()

        with patch("asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread:
            mock_to_thread.side_effect = Exception("Connection timeout")
            service = GeocodingService(
                place_index_name="test-index",
                confidence_threshold=0.8,
                client=client,
            )

            with pytest.raises(ExternalServiceError, match="Geocoding failed"):
                await service.geocode_address("123 Main St")


class TestGetClient:
    """Tests for _get_client method."""

    def test_get_client_creates_client_when_none(self) -> None:
        with patch("src.user_management.services.geocoding_service._boto3") as mock_boto3:
            mock_client = MagicMock()
            mock_boto3.client.return_value = mock_client
            service = GeocodingService(
                place_index_name="test-index",
                confidence_threshold=0.8,
                client=None,
            )

            result = service._get_client()

            assert result == mock_client
            mock_boto3.client.assert_called_once_with("location")


class TestParseLocationResult:
    """Tests for _parse_location_result method."""

    def test_parse_result_missing_coordinates_returns_none(self) -> None:
        service = GeocodingService(
            place_index_name="test-index",
            confidence_threshold=0.8,
        )
        response = {
            "Results": [
                {
                    "Relevance": 0.95,
                    "Place": {
                        "Geometry": {"Point": [42.0]},
                    },
                }
            ]
        }

        result = service._parse_location_result(response)

        assert result is None
