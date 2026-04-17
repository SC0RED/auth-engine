"""Factory-boy factories for Facility model."""

from uuid import uuid4

import factory

from src.user_management.models.facility import Facility
from tests.factories.base import AsyncModelFactory


class FacilityFactory(AsyncModelFactory):
    """Factory for creating Facility test instances."""

    class Meta:
        model = Facility

    id = factory.LazyFunction(uuid4)
    name = factory.Faker("city")
    organization_id = None
    facility_type = "acute_care"
    address_line_1 = factory.Faker("street_address")
    address_line_2 = None
    city = factory.Faker("city")
    county = factory.Faker("city")
    state_province = factory.Faker("state_abbr")
    postal_code = factory.Faker("zipcode")
    country = "US"
    latitude = None
    longitude = None
    is_geocoded = False
    timezone = "America/New_York"
    status = "active"
    is_active = True
    attributes = None
    emitter_settings = None

    class Params:
        inactive = factory.Trait(status="inactive", is_active=False)
        onboarding = factory.Trait(status="onboarding")
        geocoded = factory.Trait(
            latitude=factory.Faker("latitude"),
            longitude=factory.Faker("longitude"),
            is_geocoded=True,
        )
