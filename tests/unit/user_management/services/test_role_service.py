"""Tests for role service."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.core.middleware.permissions import _permission_cache
from src.exceptions import ConflictError, NotFoundError, ValidationError
from src.user_management.models.role import Role
from src.user_management.schemas.role import (
    RoleCreate,
    RolePermissionPayload,
    RoleUpdate,
)
from src.user_management.services.role_service import RoleService


@pytest.fixture(autouse=True)
def _mock_event_publisher() -> Generator[MagicMock, None, None]:
    with patch("src.user_management.services.role_service.publish_event") as mock:
        yield mock


def _make_role(
    *,
    name: str = "Test Role",
    organization_id=None,
    is_system_role: bool = False,
) -> MagicMock:
    """Build a mock Role model."""
    mock_role = MagicMock()
    mock_role.id = uuid4()
    mock_role.name = name
    mock_role.description = "Test role description"
    mock_role.organization_id = organization_id
    mock_role.is_system_role = is_system_role
    mock_role.is_internal = organization_id is None
    mock_role.permissions = []
    return mock_role


def _make_screen(
    *,
    code: str = "test_screen",
    is_internal: bool = False,
    is_active: bool = True,
) -> MagicMock:
    """Build a mock Screen model."""
    mock_screen = MagicMock()
    mock_screen.id = uuid4()
    mock_screen.code = code
    mock_screen.name = "Test Screen"
    mock_screen.is_internal = is_internal
    mock_screen.is_active = is_active
    return mock_screen


def _make_session(role=None, screen=None, user_count: int = 0) -> AsyncMock:
    """Build a mock async session."""
    session = AsyncMock()
    session.add = MagicMock()

    def execute_side_effect(*args, **kwargs):
        mock_result = MagicMock()
        if role is not None:
            mock_result.scalar_one_or_none.return_value = role
            mock_result.scalars.return_value.all.return_value = [role]
        elif screen is not None:
            mock_result.scalar_one_or_none.return_value = screen
            mock_result.scalars.return_value.all.return_value = [screen]
        else:
            mock_result.scalar_one_or_none.return_value = None
            mock_result.scalars.return_value.all.return_value = []

        if user_count > 0:
            mock_result.scalar.return_value = user_count
        else:
            mock_result.scalar.return_value = 0

        return mock_result

    session.execute = AsyncMock(side_effect=execute_side_effect)
    return session


def _make_create_data() -> RoleCreate:
    """Build a RoleCreate schema."""
    return RoleCreate(
        name="Test Role",
        description="Test role description",
        permissions=[
            RolePermissionPayload(
                screen_code="dashboard",
                can_view=True,
                can_create=False,
                can_edit=False,
                can_delete=False,
            )
        ],
    )


class TestCreateRole:
    """Tests for create_role method."""

    @pytest.mark.asyncio
    async def test_sets_is_internal_on_role_creation(self, _mock_event_publisher) -> None:
        screen = _make_screen(code="dashboard", is_internal=True)
        session = AsyncMock()
        session.add = MagicMock()
        created_role = None

        def add_side_effect(obj):
            nonlocal created_role
            if isinstance(obj, Role):
                created_role = obj

        session.add = MagicMock(side_effect=add_side_effect)

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = None
            elif call_count[0] == 2:
                mock_result.scalars.return_value.all.return_value = [screen]
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = screen
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = RoleCreate(
            name="Internal Role",
            description="Test",
            permissions=[
                RolePermissionPayload(
                    screen_code="dashboard",
                    can_view=True,
                    can_create=False,
                    can_edit=False,
                    can_delete=False,
                )
            ],
        )

        await service.create_role(data, organization_id=None, is_internal=True)

        assert created_role is not None
        assert created_role.is_internal is True

    @pytest.mark.asyncio
    async def test_creates_custom_role_with_permissions(self, _mock_event_publisher) -> None:
        org_id = uuid4()
        screen = _make_screen(code="dashboard", is_internal=False)
        session = AsyncMock()
        session.add = MagicMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: name uniqueness check (return None)
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = None
            # Second call: screen validation (return list of screens)
            elif call_count[0] == 2:
                mock_result.scalars.return_value.all.return_value = [screen]
            # Third call: individual screen lookup for permission creation
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = screen
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = _make_create_data()

        _result = await service.create_role(data, organization_id=org_id)

        session.add.assert_called()
        _mock_event_publisher.assert_called_once()


class TestGetRole:
    """Tests for get_role method."""

    @pytest.mark.asyncio
    async def test_returns_role_when_found(self) -> None:
        role = _make_role()
        session = _make_session(role)
        service = RoleService(session=session)

        result = await service.get_role(role.id)

        assert result.id == role.id

    @pytest.mark.asyncio
    async def test_raises_not_found_when_role_missing(self) -> None:
        session = _make_session()
        service = RoleService(session=session)

        with pytest.raises(NotFoundError, match=r"Role .* not found"):
            await service.get_role(uuid4())

    @pytest.mark.asyncio
    async def test_returns_role_when_organization_matches(self) -> None:
        org_id = uuid4()
        role = _make_role(organization_id=org_id)
        session = _make_session(role)
        service = RoleService(session=session)

        result = await service.get_role(role.id, organization_id=org_id)

        assert result.id == role.id

    @pytest.mark.asyncio
    async def test_raises_not_found_when_organization_mismatches(self) -> None:
        org_id = uuid4()
        wrong_org_id = uuid4()
        role = _make_role(organization_id=org_id)
        session = AsyncMock()

        def execute_side_effect(*args, **kwargs):
            mock_result = MagicMock()
            mock_result.scalar_one_or_none.return_value = None
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)

        with pytest.raises(NotFoundError, match=r"Role .* not found"):
            await service.get_role(role.id, organization_id=wrong_org_id)


class TestListRoles:
    """Tests for list_roles method."""

    @pytest.mark.asyncio
    @patch("src.user_management.services.role_service.paginate_query")
    async def test_lists_roles_with_pagination(self, mock_paginate) -> None:
        roles = [_make_role(name=f"Role {i}") for i in range(3)]
        mock_paginate.return_value = (roles, 3)
        session = AsyncMock()
        service = RoleService(session=session)

        result, total = await service.list_roles(page=1, page_size=10)

        assert len(result) == 3
        assert total == 3

    @pytest.mark.asyncio
    @patch("src.user_management.services.role_service.paginate_query")
    async def test_filters_by_organization_id(self, mock_paginate) -> None:
        org_id = uuid4()
        roles = [_make_role(organization_id=org_id)]
        mock_paginate.return_value = (roles, 1)
        session = AsyncMock()
        service = RoleService(session=session)

        result, _total = await service.list_roles(organization_id=org_id)

        assert len(result) == 1

    @pytest.mark.asyncio
    @patch("src.user_management.services.role_service.paginate_query")
    async def test_excludes_system_roles_when_requested(self, mock_paginate) -> None:
        roles = [_make_role(is_system_role=False)]
        mock_paginate.return_value = (roles, 1)
        session = AsyncMock()
        service = RoleService(session=session)

        result, _total = await service.list_roles(include_system_roles=False)

        assert len(result) == 1


class TestUpdateRole:
    """Tests for update_role method."""

    @pytest.mark.asyncio
    async def test_updates_custom_role_properties(self) -> None:
        role = _make_role(is_system_role=False)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get_role
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = role
            # Second call: name uniqueness check (return None, name is unique)
            elif call_count[0] == 2:
                mock_result.scalar_one_or_none.return_value = None
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = RoleUpdate(name="Updated Role Name")

        _result = await service.update_role(role.id, data)

        assert _result.name == "Updated Role Name"

    @pytest.mark.asyncio
    async def test_raises_validation_error_for_system_role(self) -> None:
        system_role = _make_role(is_system_role=True)
        session = AsyncMock()

        def execute_side_effect(*args, **kwargs):
            mock_result = MagicMock()
            mock_result.scalar_one_or_none.return_value = system_role
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = RoleUpdate(name="Try Update")

        with pytest.raises(ValidationError, match="System roles cannot be modified"):
            await service.update_role(system_role.id, data)

    @pytest.mark.asyncio
    async def test_raises_conflict_for_duplicate_name(self) -> None:
        role = _make_role(name="Original", is_system_role=False)
        existing_role = _make_role(name="Taken", is_system_role=False)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get_role
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = role
            # Second call: name uniqueness check - return existing role with that name
            elif call_count[0] == 2:
                mock_result.scalar_one_or_none.return_value = existing_role
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = RoleUpdate(name="Taken")

        with pytest.raises(ConflictError, match="Role name already exists"):
            await service.update_role(role.id, data)

    @pytest.mark.asyncio
    async def test_updates_role_with_new_permissions(self) -> None:
        role = _make_role(is_system_role=False)
        screen = _make_screen(code="dashboard", is_internal=False)
        session = AsyncMock()
        session.add = MagicMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get_role
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = role
            # Second call: screen validation
            elif call_count[0] == 2:
                mock_result.scalars.return_value.all.return_value = [screen]
            # Third call: delete existing permissions
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = None
            # Fourth call: individual screen lookup for permission creation
            elif call_count[0] == 4:
                mock_result.scalar_one_or_none.return_value = screen
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = RoleUpdate(
            permissions=[
                RolePermissionPayload(
                    screen_code="dashboard",
                    can_view=True,
                    can_create=False,
                    can_edit=False,
                    can_delete=False,
                )
            ]
        )

        _result = await service.update_role(role.id, data)

        session.add.assert_called()

    @pytest.mark.asyncio
    async def test_invalidates_permission_cache_on_permission_update(self) -> None:
        role = _make_role(is_system_role=False)
        screen = _make_screen(code="dashboard", is_internal=False)
        session = AsyncMock()
        session.add = MagicMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = role
            elif call_count[0] == 2:
                mock_result.scalars.return_value.all.return_value = [screen]
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = None
            elif call_count[0] == 4:
                mock_result.scalar_one_or_none.return_value = screen
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)

        # Seed the cache with a fake entry
        cache_key = str(role.id)
        _permission_cache[cache_key] = (float("inf"), {("dashboard", "view")})

        data = RoleUpdate(
            permissions=[
                RolePermissionPayload(
                    screen_code="dashboard",
                    can_view=True,
                    can_create=True,
                    can_edit=False,
                    can_delete=False,
                )
            ]
        )

        await service.update_role(role.id, data)

        # Cache entry should have been invalidated
        assert cache_key not in _permission_cache


class TestPermissionValidation:
    """Tests for permission validation."""

    @pytest.mark.asyncio
    async def test_raises_validation_error_for_missing_screen(self) -> None:
        org_id = uuid4()
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: name uniqueness check
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = None
            # Second call: screen validation - return empty list
            elif call_count[0] == 2:
                mock_result.scalars.return_value.all.return_value = []
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = _make_create_data()

        with pytest.raises(ValidationError, match="Screens not found"):
            await service.create_role(data, organization_id=org_id)

    @pytest.mark.asyncio
    async def test_raises_validation_error_for_internal_role_with_tenant_screen(self) -> None:
        org_id = uuid4()
        screen = _make_screen(code="dashboard", is_internal=False)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: name uniqueness check
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = None
            # Second call: screen validation - return tenant screen
            elif call_count[0] == 2:
                mock_result.scalars.return_value.all.return_value = [screen]
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = _make_create_data()

        with pytest.raises(ValidationError, match="Internal roles cannot have tenant screen"):
            await service.create_role(data, organization_id=org_id, is_internal=True)

    @pytest.mark.asyncio
    async def test_raises_validation_error_for_tenant_role_with_internal_screen(self) -> None:
        org_id = uuid4()
        screen = _make_screen(code="dashboard", is_internal=True)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: name uniqueness check
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = None
            # Second call: screen validation - return internal screen
            elif call_count[0] == 2:
                mock_result.scalars.return_value.all.return_value = [screen]
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = _make_create_data()

        with pytest.raises(ValidationError, match="Tenant roles cannot have internal screen"):
            await service.create_role(data, organization_id=org_id, is_internal=False)

    @pytest.mark.asyncio
    async def test_raises_validation_error_for_duplicate_screen_codes(self) -> None:
        org_id = uuid4()
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: name uniqueness check
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = None
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = RoleCreate(
            name="Test Role",
            permissions=[
                RolePermissionPayload(screen_code="dashboard", can_view=True),
                RolePermissionPayload(screen_code="dashboard", can_edit=True),
            ],
        )

        with pytest.raises(ValidationError, match="Duplicate screen codes"):
            await service.create_role(data, organization_id=org_id)

    @pytest.mark.asyncio
    async def test_raises_validation_error_for_inactive_screen(self) -> None:
        org_id = uuid4()
        screen = _make_screen(code="dashboard", is_active=False)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: name uniqueness check
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = None
            # Second call: screen validation - return inactive screen
            elif call_count[0] == 2:
                mock_result.scalars.return_value.all.return_value = [screen]
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        data = _make_create_data()

        with pytest.raises(ValidationError, match="Screen is inactive"):
            await service.create_role(data, organization_id=org_id)


class TestDeleteRole:
    """Tests for delete_role method."""

    @pytest.mark.asyncio
    async def test_raises_validation_error_for_system_role(self) -> None:
        system_role = _make_role(is_system_role=True)
        session = AsyncMock()

        def execute_side_effect(*args, **kwargs):
            mock_result = MagicMock()
            mock_result.scalar_one_or_none.return_value = system_role
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)

        with pytest.raises(ValidationError, match="System roles cannot be deleted"):
            await service.delete_role(system_role.id)

    @pytest.mark.asyncio
    async def test_raises_conflict_when_role_has_users(self) -> None:
        role = _make_role(is_system_role=False)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get role
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = role
            # Second call: user count
            else:
                mock_result.scalar.return_value = 5
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)

        with pytest.raises(ValidationError, match=r"Cannot delete role with .* active users"):
            await service.delete_role(role.id)

    @pytest.mark.asyncio
    async def test_deletes_empty_custom_role(self) -> None:
        role = _make_role(is_system_role=False)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get role
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = role
            # Second call: user count
            else:
                mock_result.scalar.return_value = 0
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)

        await service.delete_role(role.id)

        # Verify role was deactivated
        assert role.is_active is False

    @pytest.mark.asyncio
    async def test_publishes_role_deactivated_event(self, _mock_event_publisher) -> None:
        role = _make_role(is_system_role=False)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = role
            else:
                mock_result.scalar.return_value = 0
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)

        await service.delete_role(role.id)

        _mock_event_publisher.assert_called_once_with(
            "RoleDeactivated",
            {
                "role_id": str(role.id),
                "name": role.name,
                "organization_id": None,
            },
        )


class TestUpdateRolePermissionsScreenNotFound:
    """Test _update_role_permissions when a screen code doesn't exist."""

    @pytest.mark.asyncio
    async def test_screen_not_found_raises_validation_error(self) -> None:
        role = _make_role(organization_id=uuid4())
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] == 1:
                # Delete existing permissions
                return mock_result
            # Screen lookup returns None
            mock_result.scalar_one_or_none.return_value = None
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = RoleService(session=session)
        permissions = [
            RolePermissionPayload(screen_code="nonexistent_screen", can_view=True),
        ]

        with pytest.raises(ValidationError, match="Screen with code"):
            await service._update_role_permissions(role.id, permissions)


class TestValidatePermissionsEmptyList:
    """Test _validate_permissions with empty permissions list."""

    @pytest.mark.asyncio
    async def test_empty_permissions_returns_early(self) -> None:
        session = AsyncMock()
        service = RoleService(session=session)

        await service._validate_permissions([], is_internal=False)

        session.execute.assert_not_called()
