"""Factory-boy factories for Role, Screen, and RolePermission models."""

from uuid import uuid4

import factory

from src.user_management.models.role import Role
from src.user_management.models.role_permission import RolePermission
from src.user_management.models.screen import Screen
from tests.factories.base import AsyncModelFactory


class ScreenFactory(AsyncModelFactory):
    """Factory for creating Screen test instances."""

    class Meta:
        model = Screen

    id = factory.LazyFunction(uuid4)
    code = factory.Sequence(lambda n: f"SCREEN_{n}")
    name = factory.Faker("word")
    description = factory.Faker("sentence")
    module = factory.Faker("word")
    is_internal = False
    is_active = True
    display_order = factory.Sequence(lambda n: n)

    class Params:
        internal = factory.Trait(is_internal=True)


class RoleFactory(AsyncModelFactory):
    """Factory for creating Role test instances."""

    class Meta:
        model = Role

    id = factory.LazyFunction(uuid4)
    name = factory.Faker("job")
    description = factory.Faker("sentence")
    organization_id = None
    is_system_role = False
    is_internal = False
    status = "active"
    is_active = True
    created_by = None

    class Params:
        system_role = factory.Trait(is_system_role=True, organization_id=None)
        internal_role = factory.Trait(is_internal=True, organization_id=None)
        inactive = factory.Trait(status="inactive", is_active=False)


class RolePermissionFactory(AsyncModelFactory):
    """Factory for creating RolePermission test instances."""

    class Meta:
        model = RolePermission

    id = factory.LazyFunction(uuid4)
    role_id = None  # Must be provided explicitly
    screen_id = None  # Must be provided explicitly
    can_view = True
    can_create = False
    can_edit = False
    can_delete = False

    class Params:
        full_access = factory.Trait(
            can_view=True,
            can_create=True,
            can_edit=True,
            can_delete=True,
        )
        read_only = factory.Trait(
            can_view=True,
            can_create=False,
            can_edit=False,
            can_delete=False,
        )
