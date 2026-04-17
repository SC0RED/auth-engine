"""AWS Location Service geocoding wrapper.

Wraps boto3 Location Service client with async support
for geocoding facility addresses to coordinates.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from src.exceptions import ExternalServiceError
from src.logging import get_logger

_boto3: Any = None
with contextlib.suppress(ImportError):
    import boto3 as _boto3

logger = get_logger(__name__)


@dataclass
class GeocodingResult:
    """Result from a successful geocoding operation.

    Attributes:
        latitude: Geocoded latitude.
        longitude: Geocoded longitude.
        county: County name from the geocoding response.
        confidence: Confidence score from the geocoding service.
    """

    latitude: Decimal
    longitude: Decimal
    county: str | None
    confidence: float


class GeocodingService:
    """Wraps AWS Location Service for address geocoding.

    Args:
        place_index_name: Name of the Location Service place index.
        confidence_threshold: Minimum confidence to accept a result.
        client: Optional boto3 location client (for testing).
    """

    def __init__(
        self,
        place_index_name: str,
        confidence_threshold: float,
        client: Any = None,  # Any: boto3 client lacks type stubs for location
    ) -> None:
        self.place_index_name = place_index_name
        self.confidence_threshold = confidence_threshold
        self.client = client

    def _get_client(self) -> Any:  # Any: boto3 client lacks type stubs
        """Get or lazily create the boto3 location client.

        Returns:
            The boto3 location client.
        """
        if self.client is None:
            self.client = _boto3.client("location")
        return self.client

    async def geocode_address(self, address_text: str) -> GeocodingResult | None:
        """Geocode an address string to coordinates.

        Args:
            address_text: Full address text to geocode.

        Returns:
            GeocodingResult if successful and above threshold, None otherwise.

        Raises:
            ExternalServiceError: If the Location Service call fails.
        """
        response = await self._call_location_service(address_text)
        return self._parse_location_result(response)

    async def _call_location_service(self, address_text: str) -> dict[str, Any]:
        """Execute the Location Service API call via thread pool.

        Args:
            address_text: Full address text to geocode.

        Returns:
            Raw response from the Location Service.

        Raises:
            ExternalServiceError: If the API call fails.
        """
        client = self._get_client()
        try:
            return await asyncio.to_thread(
                client.search_place_index_for_text,
                IndexName=self.place_index_name,
                Text=address_text,
                MaxResults=1,
            )
        except Exception as error:
            logger.exception(
                "Location Service geocoding failed",
                extra={"address_text": address_text},
            )
            raise ExternalServiceError(
                f"Geocoding failed: {error}",
                service_name="AWS Location Service",
            ) from error

    def _parse_location_result(
        self,
        response: dict[str, Any],
    ) -> GeocodingResult | None:
        """Parse the Location Service response into a GeocodingResult.

        Args:
            response: Raw Location Service response.

        Returns:
            GeocodingResult if a valid result exists, None otherwise.
        """
        results = response["Results"]
        if not results:
            logger.warning("No geocoding results returned")
            return None

        result = results[0]
        relevance = result["Relevance"]

        if relevance < self.confidence_threshold:
            logger.warning(
                "Geocoding confidence below threshold",
                extra={
                    "relevance": relevance,
                    "threshold": self.confidence_threshold,
                },
            )
            return None

        place = result["Place"]
        point = place["Geometry"]["Point"]

        min_coordinate_count = 2
        if len(point) < min_coordinate_count:
            logger.warning("Geocoding result missing coordinates")
            return None

        return GeocodingResult(
            latitude=Decimal(str(point[1])),
            longitude=Decimal(str(point[0])),
            county=place.get("SubRegion"),  # SubRegion is optional in AWS response
            confidence=relevance,
        )
