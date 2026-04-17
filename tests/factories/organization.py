"""Factory-boy factories for Organization and OrganizationType models."""

from uuid import uuid4

import factory
from sqlalchemy_utils import Ltree

from src.user_management.models.organization import Organization
from src.user_management.models.organization_type import OrganizationType
from tests.factories.base import AsyncModelFactory


class OrganizationTypeFactory(AsyncModelFactory):
    """Factory for creating OrganizationType test instances."""

    class Meta:
        model = OrganizationType

    id = factory.LazyFunction(uuid4)
    code = factory.Sequence(lambda n: f"TYPE_{n}")
    name = factory.LazyFunction(lambda: f"Type {uuid4().hex[:8]}")
    description = factory.Faker("catch_phrase")
    is_active = True


class OrganizationFactory(AsyncModelFactory):
    """Factory for creating Organization test instances."""

    class Meta:
        model = Organization

    id = factory.LazyFunction(uuid4)
    name = factory.Faker("company")
    organization_type_id = None  # Must be provided explicitly
    tenant_type = "MULTI_FACILITY"
    parent_id = None
    path = factory.Sequence(lambda n: Ltree(f"org{n}"))  # Ltree format
    depth = 0
    status = "active"
    is_active = True
    allow_platform_admin_access = False
    can_manage_child_roles = None
    can_manage_child_users = None
    can_view_child_dashboard = None
    can_receive_child_alerts = None
    settings = None
    subscription_tier = "PROFESSIONAL"
    contract_start = None
    contract_end = None
    billing_contact_email = factory.Faker("email")
    primary_contact_email = factory.Faker("email")
    onboarded_by = None
    onboarded_at = None

    class Params:
        suspended = factory.Trait(status="suspended", is_active=False)
        churned = factory.Trait(status="churned", is_active=False)
        design_partner = factory.Trait(subscription_tier="DESIGN_PARTNER")
        starter = factory.Trait(subscription_tier="STARTER")
        enterprise = factory.Trait(subscription_tier="ENTERPRISE")
        single_facility = factory.Trait(tenant_type="SINGLE_FACILITY")
