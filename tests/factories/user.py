"""Factory-boy factories for User model."""

from uuid import uuid4

import factory

from src.user_management.models.user import User
from tests.factories.base import AsyncModelFactory


class UserFactory(AsyncModelFactory):
    """Factory for creating User test instances."""

    class Meta:
        model = User

    id = factory.LazyFunction(uuid4)
    username = factory.Sequence(lambda n: f"user_{n}")
    email = factory.Sequence(lambda n: f"user_{n}@example.com")
    cognito_sub = factory.LazyAttribute(lambda obj: str(obj.id))
    authentication_provider = "native"
    name = factory.Faker("name")
    title = factory.Faker("job")
    organization_id = None
    role_id = None
    facility_access = factory.LazyFunction(list)
    notification_preferences = None
    status = "active"
    is_active = True
    is_internal = False
    force_password_change = False
    invitation_token = None
    invitation_expires_at = None
    is_default_admin = False
    last_login_at = None
    created_by = None

    class Params:
        internal_user = factory.Trait(
            is_internal=True,
            organization_id=None,
        )
        invited = factory.Trait(
            status="invited",
            is_active=False,
            invitation_token=factory.LazyFunction(lambda: f"token_{uuid4()}"),
        )
        deactivated = factory.Trait(
            status="deactivated",
            is_active=False,
        )
        requires_password_change = factory.Trait(
            force_password_change=True,
        )
        default_admin = factory.Trait(
            is_default_admin=True,
        )
        saml_auth = factory.Trait(
            authentication_provider="saml",
        )
        oidc_auth = factory.Trait(
            authentication_provider="oidc",
        )
