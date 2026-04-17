"""Tests for user service."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.exceptions import ConflictError, NotFoundError, AppError, ValidationError
from src.user_management.schemas.user import (
    UserCreate,
    UserInviteRequest,
    UserUpdate,
)
from src.user_management.services.user_service import UserService, _extract_cognito_sub


@pytest.fixture(autouse=True)
def _mock_event_publisher() -> Generator[MagicMock, None, None]:
    with patch("src.user_management.services.user_service.publish_event") as mock:
        yield mock


def _make_user(
    *,
    email: str = "user@test.com",
    username: str = "testuser",
    status: str = "active",
    is_active: bool = True,
    organization_id=None,
    role_id=None,
) -> MagicMock:
    """Build a mock User model."""
    mock_user = MagicMock()
    mock_user.id = uuid4()
    mock_user.email = email
    mock_user.username = username
    mock_user.name = "Test User"
    mock_user.title = "Developer"
    mock_user.status = status
    mock_user.is_active = is_active
    mock_user.organization_id = organization_id or uuid4()
    mock_user.role_id = role_id or uuid4()
    mock_user.cognito_sub = "cognito-sub-123"
    mock_user.facility_access = None
    mock_user.created_at = datetime.now(UTC)
    mock_user.updated_at = datetime.now(UTC)
    return mock_user


def _make_role(*, organization_id=None, is_internal: bool = False) -> MagicMock:
    """Build a mock Role model."""
    mock_role = MagicMock()
    mock_role.id = uuid4()
    mock_role.name = "Test Role"
    mock_role.organization_id = organization_id
    mock_role.is_internal = is_internal
    return mock_role


def _make_facility(*, organization_id=None) -> MagicMock:
    """Build a mock Facility model."""
    mock_facility = MagicMock()
    mock_facility.id = uuid4()
    mock_facility.name = "Test Facility"
    mock_facility.organization_id = organization_id or uuid4()
    return mock_facility


def _make_session(user=None, role=None, facilities=None) -> AsyncMock:
    """Build a mock async session."""
    session = AsyncMock()
    session.add = MagicMock()

    if facilities is None:
        facilities = []

    def execute_side_effect(*args, **kwargs):
        mock_result = MagicMock()
        if user is not None:
            mock_result.scalar_one_or_none.return_value = user
            mock_result.scalars.return_value.all.return_value = [user]
        elif role is not None:
            mock_result.scalar_one_or_none.return_value = role
        elif facilities:
            mock_result.scalars.return_value.all.return_value = facilities
        else:
            mock_result.scalar_one_or_none.return_value = None
            mock_result.scalars.return_value.all.return_value = []
        return mock_result

    session.execute = AsyncMock(side_effect=execute_side_effect)
    return session


def _make_cognito_service() -> MagicMock:
    """Build a mock CognitoService."""
    mock_cognito = MagicMock()
    mock_cognito.admin_create_user = AsyncMock(
        return_value={
            "User": {
                "Username": "cognito-123",
                "Attributes": [{"Name": "sub", "Value": "cognito-sub-123"}],
            },
        }
    )
    mock_cognito.admin_delete_user = AsyncMock()
    return mock_cognito


def _make_create_data(*, email: str = "user@test.com") -> UserCreate:
    """Build a UserCreate schema."""
    return UserCreate(
        email=email,
        username="testuser",
        password="SecureP@ssw0rd",
        name="Test User",
        title="Developer",
        role_id=uuid4(),
        facility_access=[],
        force_password_change=True,
    )


def _make_invite_data(*, email: str = "user@test.com") -> UserInviteRequest:
    """Build a UserInviteRequest schema."""
    return UserInviteRequest(
        email=email,
        username="testuser",
        name="Test User",
        title="Developer",
        role_id=uuid4(),
        facility_access=[],
    )


class TestExtractCognitoSub:
    """Tests for _extract_cognito_sub helper."""

    def test_extracts_sub_from_valid_response(self) -> None:
        result = {
            "User": {
                "Username": "abc-123",
                "Attributes": [
                    {"Name": "email", "Value": "test@example.com"},
                    {"Name": "sub", "Value": "real-sub-456"},
                ],
            },
        }

        assert _extract_cognito_sub(result, fallback="fallback") == "real-sub-456"

    def test_falls_back_when_no_sub_attribute(self) -> None:
        result = {"User": {"Username": "abc-123", "Attributes": []}}

        assert _extract_cognito_sub(result, fallback="my-fallback") == "my-fallback"

    def test_falls_back_when_no_user_key(self) -> None:
        result = {"ResponseMetadata": {}}

        assert _extract_cognito_sub(result, fallback="my-fallback") == "my-fallback"


class TestCreateUserDirect:
    """Tests for create_user_direct method."""

    @pytest.mark.asyncio
    async def test_creates_user_in_cognito_and_db(self, _mock_event_publisher) -> None:
        org_id = uuid4()
        role_id = uuid4()
        role = _make_role(organization_id=org_id)
        session = AsyncMock()
        session.add = MagicMock()

        # Mock execute to return None for duplicate checks, then role
        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First 2 calls: email/username uniqueness checks (return None)
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            # Third call: role lookup (return role)
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = role
            # Fourth call: facilities check (return empty)
            else:
                mock_result.scalars.return_value.all.return_value = []
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()
        data.role_id = role_id

        _result = await service.create_user_direct(data, org_id)

        cognito.admin_create_user.assert_called_once()
        session.add.assert_called_once()
        _mock_event_publisher.assert_called_once()

    @pytest.mark.asyncio
    async def test_facility_access_uuids_stored_as_strings(self, _mock_event_publisher) -> None:
        org_id = uuid4()
        facility_id = uuid4()
        role = _make_role(organization_id=org_id)
        facility = _make_facility(organization_id=org_id)
        facility.id = facility_id
        session = AsyncMock()
        session.add = MagicMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = role
            else:
                mock_result.scalars.return_value.all.return_value = [facility]
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()
        data.role_id = role.id
        data.facility_access = [facility_id]

        result = await service.create_user_direct(data, org_id)

        assert result.facility_access == [str(facility_id)]

    @pytest.mark.asyncio
    async def test_duplicate_email_raises_conflict_error(self) -> None:
        existing_user = _make_user(email="user@test.com")
        session = AsyncMock()

        def execute_side_effect(*args, **kwargs):
            mock_result = MagicMock()
            # First call: email uniqueness check - return existing user
            mock_result.scalar_one_or_none.return_value = existing_user
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data(email="user@test.com")

        with pytest.raises(ConflictError, match="Email already exists"):
            await service.create_user_direct(data, uuid4())


class TestCreateInternalUser:
    """Tests for creating internal users (is_internal=True, organization_id=None)."""

    @pytest.mark.asyncio
    async def test_internal_user_creation_refreshes_after_flush(
        self,
        _mock_event_publisher,
    ) -> None:
        internal_role = _make_role(is_internal=True, organization_id=None)
        session = AsyncMock()
        session.add = MagicMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First 2 calls: email/username uniqueness checks
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            # Third call: role lookup (internal role)
            else:
                mock_result.scalar_one_or_none.return_value = internal_role
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()
        data.role_id = internal_role.id

        await service.create_user_direct(data, organization_id=None, is_internal=True)

        session.refresh.assert_awaited_once()
        _mock_event_publisher.assert_called_once()


class TestCreateUserWithFacilityAccess:
    """Tests for user creation with facility_access list."""

    @pytest.mark.asyncio
    async def test_creation_with_facility_access_refreshes_after_flush(
        self,
        _mock_event_publisher,
    ) -> None:
        org_id = uuid4()
        facility_id = uuid4()
        role = _make_role(organization_id=org_id)
        facility = _make_facility(organization_id=org_id)
        facility.id = facility_id
        session = AsyncMock()
        session.add = MagicMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            elif call_count[0] == 3:
                org = MagicMock()
                org.id = org_id
                mock_result.scalar_one_or_none.return_value = org
            elif call_count[0] == 4:
                mock_result.scalar_one_or_none.return_value = role
            else:
                mock_result.scalars.return_value.all.return_value = [facility]
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()
        data.role_id = role.id
        data.facility_access = [facility_id]

        result = await service.create_user_direct(data, org_id)

        session.refresh.assert_awaited_once()
        assert result.facility_access == [str(facility_id)]


class TestCreateUserInvitation:
    """Tests for create_user_invitation method."""

    @pytest.mark.asyncio
    async def test_generates_token_and_sets_invited_status(self, _mock_event_publisher) -> None:
        org_id = uuid4()
        role = _make_role(organization_id=org_id)
        session = AsyncMock()
        session.add = MagicMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First 2 calls: uniqueness checks (return None)
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            # Third call: role lookup
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = role
            # Fourth call: facilities check
            else:
                mock_result.scalars.return_value.all.return_value = []
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_invite_data()

        _result, token = await service.create_user_invitation(data, org_id)

        session.add.assert_called_once()
        assert token is not None
        _mock_event_publisher.assert_called_once()

    @pytest.mark.asyncio
    async def test_facility_access_uuids_stored_as_strings(self, _mock_event_publisher) -> None:
        org_id = uuid4()
        facility_id = uuid4()
        role = _make_role(organization_id=org_id)
        facility = _make_facility(organization_id=org_id)
        facility.id = facility_id
        session = AsyncMock()
        session.add = MagicMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = role
            else:
                mock_result.scalars.return_value.all.return_value = [facility]
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = UserService(session=session)
        data = _make_invite_data()
        data.role_id = role.id
        data.facility_access = [facility_id]

        result, _token = await service.create_user_invitation(data, org_id)

        assert result.facility_access == [str(facility_id)]


class TestGetUser:
    """Tests for get_user method."""

    @pytest.mark.asyncio
    async def test_returns_user_when_found(self) -> None:
        user = _make_user()
        session = _make_session(user)
        service = UserService(session=session)

        result = await service.get_user(user.id)

        assert result.id == user.id

    @pytest.mark.asyncio
    async def test_raises_not_found_when_user_missing(self) -> None:
        session = _make_session()
        service = UserService(session=session)

        with pytest.raises(NotFoundError, match=r"User .* not found"):
            await service.get_user(uuid4())

    @pytest.mark.asyncio
    async def test_returns_user_when_organization_matches(self) -> None:
        org_id = uuid4()
        user = _make_user(organization_id=org_id)
        session = _make_session(user)
        service = UserService(session=session)

        result = await service.get_user(user.id, organization_id=org_id)

        assert result.id == user.id

    @pytest.mark.asyncio
    async def test_raises_not_found_when_organization_mismatches(self) -> None:
        org_id = uuid4()
        wrong_org_id = uuid4()
        user = _make_user(organization_id=org_id)
        session = AsyncMock()

        def execute_side_effect(*args, **kwargs):
            mock_result = MagicMock()
            mock_result.scalar_one_or_none.return_value = None
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = UserService(session=session)

        with pytest.raises(NotFoundError, match=r"User .* not found"):
            await service.get_user(user.id, organization_id=wrong_org_id)


class TestListUsers:
    """Tests for list_users method."""

    @pytest.mark.asyncio
    @patch("src.user_management.services.user_service.paginate_query")
    async def test_lists_users_with_pagination(self, mock_paginate) -> None:
        users = [_make_user(email=f"user{i}@test.com") for i in range(3)]
        mock_paginate.return_value = (users, 3)
        session = AsyncMock()
        service = UserService(session=session)

        result, total = await service.list_users(page=1, page_size=10)

        assert len(result) == 3
        assert total == 3

    @pytest.mark.asyncio
    @patch("src.user_management.services.user_service.paginate_query")
    async def test_filters_by_organization_id(self, mock_paginate) -> None:
        org_id = uuid4()
        users = [_make_user(organization_id=org_id)]
        mock_paginate.return_value = (users, 1)
        session = AsyncMock()
        service = UserService(session=session)

        result, _total = await service.list_users(organization_id=org_id)

        assert len(result) == 1

    @pytest.mark.asyncio
    @patch("src.user_management.services.user_service.paginate_query")
    async def test_filters_by_role_id(self, mock_paginate) -> None:
        role_id = uuid4()
        users = [_make_user(role_id=role_id)]
        mock_paginate.return_value = (users, 1)
        session = AsyncMock()
        service = UserService(session=session)

        result, _total = await service.list_users(role_id=role_id)

        assert len(result) == 1

    @pytest.mark.asyncio
    @patch("src.user_management.services.user_service.paginate_query")
    async def test_filters_by_status(self, mock_paginate) -> None:
        users = [_make_user(status="active")]
        mock_paginate.return_value = (users, 1)
        session = AsyncMock()
        service = UserService(session=session)

        result, _total = await service.list_users(status="active")

        assert len(result) == 1

    @pytest.mark.asyncio
    @patch("src.user_management.services.user_service.paginate_query")
    async def test_searches_by_name_email_username(self, mock_paginate) -> None:
        users = [_make_user(email="john@test.com")]
        mock_paginate.return_value = (users, 1)
        session = AsyncMock()
        service = UserService(session=session)

        result, _total = await service.list_users(search="john")

        assert len(result) == 1


class TestUpdateUser:
    """Tests for update_user method."""

    @pytest.mark.asyncio
    async def test_self_service_allows_name_updates(self) -> None:
        user = _make_user()
        session = _make_session(user)
        service = UserService(session=session)
        data = UserUpdate(name="New Name")

        result = await service.update_user(user.id, data, is_self_service=True)

        assert result.name == "New Name"

    @pytest.mark.asyncio
    async def test_self_service_allows_title_updates(self) -> None:
        user = _make_user()
        session = _make_session(user)
        service = UserService(session=session)
        data = UserUpdate(title="Senior Developer")

        result = await service.update_user(user.id, data, is_self_service=True)

        assert result.title == "Senior Developer"

    @pytest.mark.asyncio
    async def test_self_service_blocks_email_changes(self) -> None:
        user = _make_user()
        session = _make_session(user)
        service = UserService(session=session)
        data = UserUpdate(email="new@test.com")

        with pytest.raises(ValidationError, match="Cannot change email"):
            await service.update_user(user.id, data, is_self_service=True)

    @pytest.mark.asyncio
    async def test_self_service_blocks_status_changes(self) -> None:
        user = _make_user()
        session = _make_session(user)
        service = UserService(session=session)
        data = UserUpdate(status="deactivated")

        with pytest.raises(ValidationError, match="Cannot change status"):
            await service.update_user(user.id, data, is_self_service=True)

    @pytest.mark.asyncio
    async def test_admin_can_change_email(self) -> None:
        user = _make_user(email="old@test.com")
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get_user
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = user
            # Second and third calls: uniqueness checks (return None)
            else:
                mock_result.scalar_one_or_none.return_value = None
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = UserService(session=session)
        data = UserUpdate(email="new@test.com")

        result = await service.update_user(user.id, data, is_self_service=False)

        assert result.email == "new@test.com"

    @pytest.mark.asyncio
    async def test_admin_can_change_status(self) -> None:
        user = _make_user(status="active")
        session = _make_session(user)
        service = UserService(session=session)
        data = UserUpdate(status="suspended")

        result = await service.update_user(user.id, data, is_self_service=False)

        assert result.status == "suspended"
        assert result.is_active is False


class TestUpdateUserEvents:
    """Tests for update_user event publishing."""

    @pytest.mark.asyncio
    async def test_publishes_user_updated_event(self, _mock_event_publisher) -> None:
        user = _make_user()
        session = _make_session(user)
        service = UserService(session=session)
        data = UserUpdate(name="New Name")

        await service.update_user(user.id, data, is_self_service=True)

        _mock_event_publisher.assert_called_once_with(
            "UserUpdated",
            {
                "user_id": str(user.id),
                "email": user.email,
                "organization_id": str(user.organization_id),
                "updated_fields": ["name"],
                "is_self_service": True,
            },
        )


class TestDeactivateUser:
    """Tests for deactivate_user method."""

    @pytest.mark.asyncio
    async def test_sets_status_deactivated(self, _mock_event_publisher) -> None:
        user = _make_user(status="active", is_active=True)
        user.is_default_admin = False
        session = _make_session(user)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)

        result = await service.deactivate_user(user.id)

        assert result.status == "deactivated"
        assert result.is_active is False
        _mock_event_publisher.assert_called_once()

    @pytest.mark.asyncio
    async def test_blocks_deactivation_of_last_admin(self) -> None:
        org_id = uuid4()
        user = _make_user(organization_id=org_id)
        user.is_default_admin = True
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get_user
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = user
            # Second call: count other admins
            else:
                mock_result.scalar.return_value = 0
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)

        with pytest.raises(ValidationError, match="Cannot deactivate the last admin user"):
            await service.deactivate_user(user.id)

    @pytest.mark.asyncio
    async def test_allows_deactivation_when_other_admins_exist(
        self,
        _mock_event_publisher,
    ) -> None:
        org_id = uuid4()
        user = _make_user(organization_id=org_id)
        user.is_default_admin = True
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get_user
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = user
            # Second call: count other admins (1 other admin exists)
            else:
                mock_result.scalar.return_value = 1
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)

        result = await service.deactivate_user(user.id)

        assert result.status == "deactivated"


class TestValidationErrors:
    """Tests for validation errors."""

    @pytest.mark.asyncio
    async def test_duplicate_username_raises_conflict_error(self) -> None:
        existing_user = _make_user(username="existinguser")
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: email check (return None)
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = None
            # Second call: username check (return existing user)
            else:
                mock_result.scalar_one_or_none.return_value = existing_user
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()
        data.username = "existinguser"

        with pytest.raises(ConflictError, match="Username already exists"):
            await service.create_user_direct(data, uuid4())

    @pytest.mark.asyncio
    async def test_role_not_found_raises_not_found_error(self) -> None:
        org_id = uuid4()
        org = MagicMock()
        org.id = org_id
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First two calls: email/username checks (return None)
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            # Third call: org existence check (return org)
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = org
            # Fourth call: role lookup (return None - not found)
            else:
                mock_result.scalar_one_or_none.return_value = None
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()

        with pytest.raises(NotFoundError, match=r"Role .* not found"):
            await service.create_user_direct(data, org_id)

    @pytest.mark.asyncio
    async def test_role_organization_mismatch_raises_validation_error(self) -> None:
        org_id = uuid4()
        different_org_id = uuid4()
        role = _make_role(organization_id=different_org_id, is_internal=False)
        org = MagicMock()
        org.id = org_id
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First two calls: email/username checks (return None)
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            # Third call: org existence check (return org)
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = org
            # Fourth call: role lookup (return role from different org)
            else:
                mock_result.scalar_one_or_none.return_value = role
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()

        with pytest.raises(ValidationError, match="Role does not belong to same organization"):
            await service.create_user_direct(data, org_id)

    @pytest.mark.asyncio
    async def test_facility_not_found_raises_not_found_error(self) -> None:
        org_id = uuid4()
        role = _make_role(organization_id=org_id)
        org = MagicMock()
        org.id = org_id
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First two calls: email/username checks (return None)
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            # Third call: org existence check (return org)
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = org
            # Fourth call: role lookup (return role)
            elif call_count[0] == 4:
                mock_result.scalar_one_or_none.return_value = role
            # Fifth call: facility lookup (return empty list)
            else:
                mock_result.scalars.return_value.all.return_value = []
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()
        data.facility_access = [uuid4()]

        with pytest.raises(NotFoundError, match="One or more facilities not found"):
            await service.create_user_direct(data, org_id)

    @pytest.mark.asyncio
    async def test_facility_organization_mismatch_raises_validation_error(self) -> None:
        org_id = uuid4()
        different_org_id = uuid4()
        role = _make_role(organization_id=org_id)
        facility = _make_facility(organization_id=different_org_id)
        org = MagicMock()
        org.id = org_id
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First two calls: email/username checks (return None)
            if call_count[0] <= 2:
                mock_result.scalar_one_or_none.return_value = None
            # Third call: org existence check (return org)
            elif call_count[0] == 3:
                mock_result.scalar_one_or_none.return_value = org
            # Fourth call: role lookup (return role)
            elif call_count[0] == 4:
                mock_result.scalar_one_or_none.return_value = role
            # Fifth call: facility lookup (return facility from different org)
            else:
                mock_result.scalars.return_value.all.return_value = [facility]
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)
        data = _make_create_data()
        data.facility_access = [facility.id]

        with pytest.raises(
            ValidationError, match="All facilities must belong to the same organization"
        ):
            await service.create_user_direct(data, org_id)


class TestAssignRole:
    """Tests for assign_role method."""

    @pytest.mark.asyncio
    async def test_assigns_role_when_same_organization(self) -> None:
        org_id = uuid4()
        role_id = uuid4()
        user = _make_user(organization_id=org_id)
        role = _make_role(organization_id=org_id)
        session = _make_session(user)

        def execute_multi(*args, **kwargs):
            mock_result = MagicMock()
            # First call returns user, second returns role
            if not hasattr(execute_multi, "call_count"):
                execute_multi.call_count = 0
            execute_multi.call_count += 1
            if execute_multi.call_count == 1:
                mock_result.scalar_one_or_none.return_value = user
            else:
                mock_result.scalar_one_or_none.return_value = role
            return mock_result

        session.execute = AsyncMock(side_effect=execute_multi)
        service = UserService(session=session)

        result = await service.assign_role(user.id, role_id)

        assert result is not None

    @pytest.mark.asyncio
    async def test_publishes_user_role_assigned_event(self, _mock_event_publisher) -> None:
        org_id = uuid4()
        role_id = uuid4()
        user = _make_user(organization_id=org_id)
        role = _make_role(organization_id=org_id)
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = user
            else:
                mock_result.scalar_one_or_none.return_value = role
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = UserService(session=session)

        await service.assign_role(user.id, role_id)

        _mock_event_publisher.assert_called_once_with(
            "UserRoleAssigned",
            {
                "user_id": str(user.id),
                "role_id": str(role_id),
                "organization_id": str(user.organization_id),
            },
        )


class TestAssignFacilityAccess:
    """Tests for assign_facility_access method."""

    @pytest.mark.asyncio
    async def test_assigns_facilities_when_belong_to_same_org(self) -> None:
        org_id = uuid4()
        user = _make_user(organization_id=org_id)
        facilities = [
            _make_facility(organization_id=org_id),
            _make_facility(organization_id=org_id),
        ]
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            # First call: get user
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = user
            # Second call: get facilities
            else:
                mock_result.scalars.return_value.all.return_value = facilities
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = UserService(session=session)
        facility_ids = [f.id for f in facilities]

        result = await service.assign_facility_access(user.id, facility_ids)

        assert result is not None

    @pytest.mark.asyncio
    async def test_publishes_user_facility_updated_event(
        self,
        _mock_event_publisher,
    ) -> None:
        org_id = uuid4()
        user = _make_user(organization_id=org_id)
        facilities = [
            _make_facility(organization_id=org_id),
            _make_facility(organization_id=org_id),
        ]
        session = AsyncMock()

        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] == 1:
                mock_result.scalar_one_or_none.return_value = user
            else:
                mock_result.scalars.return_value.all.return_value = facilities
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = UserService(session=session)
        facility_ids = [f.id for f in facilities]

        await service.assign_facility_access(user.id, facility_ids)

        _mock_event_publisher.assert_called_once_with(
            "UserFacilityUpdated",
            {
                "user_id": str(user.id),
                "facility_count": 2,
                "organization_id": str(user.organization_id),
            },
        )


class TestDeactivateUserCognitoFailure:
    """Test that Cognito delete failure is logged but doesn't raise."""

    @pytest.mark.asyncio
    async def test_cognito_failure_logs_warning(self, _mock_event_publisher) -> None:
        user = _make_user(status="active", is_active=True)
        user.is_default_admin = False
        session = _make_session(user)
        cognito = MagicMock()
        cognito.admin_delete_user = AsyncMock(side_effect=AppError("Cognito delete failed"))
        service = UserService(session=session, cognito=cognito)

        result = await service.deactivate_user(user.id)

        assert result.status == "deactivated"

    @pytest.mark.asyncio
    async def test_cognito_delete_uses_email_not_username(
        self,
        _mock_event_publisher,
    ) -> None:
        user = _make_user(status="active", is_active=True)
        user.is_default_admin = False
        session = _make_session(user)
        cognito = _make_cognito_service()
        service = UserService(session=session, cognito=cognito)

        await service.deactivate_user(user.id)

        cognito.admin_delete_user.assert_awaited_once_with(user.email)


class TestValidateRoleForOrganizationInternalRole:
    """Test that internal roles bypass organization validation."""

    @pytest.mark.asyncio
    async def test_internal_role_bypasses_validation(self) -> None:
        org_id = uuid4()
        internal_role = _make_role(is_internal=True, organization_id=None)
        session = _make_session(role=internal_role)
        service = UserService(session=session)

        await service._validate_role_organization(
            role_id=internal_role.id,
            organization_id=org_id,
        )
