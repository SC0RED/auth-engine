"""Tests for onboarding service."""

from __future__ import annotations

import string
from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.exceptions import ExternalServiceError
from src.user_management.schemas.onboarding import OnboardingRequest
from src.user_management.services.onboarding_service import OnboardingService


@pytest.fixture(autouse=True)
def _mock_event_publisher() -> Generator[MagicMock, None, None]:
    with patch("src.user_management.services.onboarding_service.publish_event") as mock:
        yield mock


def _make_onboarding_request() -> OnboardingRequest:
    """Build an OnboardingRequest with all required fields."""
    return OnboardingRequest(
        organization_name="Test Org",
        organization_type_id=uuid4(),
        tenant_type="SINGLE_FACILITY",
        subscription_tier="STARTER",
        facility_name="Main Facility",
        facility_type="acute_care",
        address_line_1="123 Main St",
        city="New York",
        state_province="NY",
        postal_code="10001",
        admin_email="admin@test.com",
        admin_name="Test Admin",
        admin_username="testadmin",
    )


def _make_mock_org() -> MagicMock:
    """Build a mock Organization."""
    org = MagicMock()
    org.id = uuid4()
    org.name = "Test Org"
    org.status = "active"
    return org


def _make_mock_facility() -> MagicMock:
    """Build a mock Facility."""
    facility = MagicMock()
    facility.id = uuid4()
    facility.organization_id = uuid4()
    facility.name = "Main Facility"
    return facility


def _make_mock_screen() -> MagicMock:
    """Build a mock Screen."""
    screen = MagicMock()
    screen.id = uuid4()
    screen.is_active = True
    screen.is_internal = False
    return screen


def _make_cognito_create_response(
    cognito_sub: str = "cognito-sub-123",
) -> dict:
    """Build a Cognito admin_create_user response."""
    return {
        "User": {
            "Attributes": [
                {"Name": "sub", "Value": cognito_sub},
            ]
        }
    }


def _make_service() -> tuple[OnboardingService, AsyncMock, AsyncMock, AsyncMock, AsyncMock]:
    """Build an OnboardingService with all mocked dependencies."""
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()

    mock_screen_result = MagicMock()
    mock_screen_result.scalars.return_value.all.return_value = [
        _make_mock_screen(),
    ]
    session.execute = AsyncMock(return_value=mock_screen_result)

    cognito = AsyncMock()
    cognito.admin_create_user = AsyncMock(return_value=_make_cognito_create_response())
    cognito.admin_delete_user = AsyncMock()

    organization_service = AsyncMock()
    mock_org = _make_mock_org()
    organization_service.create_organization = AsyncMock(return_value=mock_org)

    facility_service = AsyncMock()
    mock_facility = _make_mock_facility()
    facility_service.create_facility = AsyncMock(return_value=mock_facility)

    service = OnboardingService(
        session=session,
        cognito=cognito,
        organization_service=organization_service,
        facility_service=facility_service,
    )

    return service, session, cognito, organization_service, facility_service


class TestOnboardTenant:
    """Tests for onboard_tenant method."""

    @pytest.mark.asyncio
    async def test_onboard_tenant_success_creates_all_resources(
        self, _mock_event_publisher
    ) -> None:
        service, _session, cognito, org_service, facility_service = _make_service()
        request = _make_onboarding_request()

        result = await service.onboard_tenant(data=request, onboarded_by=uuid4())

        assert "organization_id" in result
        assert "facility_id" in result
        assert "admin_user_id" in result
        assert "admin_role_id" in result
        assert "viewer_role_id" in result

        org_service.create_organization.assert_awaited_once()
        facility_service.create_facility.assert_awaited_once()
        cognito.admin_create_user.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_onboard_tenant_database_failure_rolls_back_cognito_user(
        self,
    ) -> None:
        service, session, cognito, _org_service, _facility_service = _make_service()

        flush_count = 0

        async def flush_side_effect():
            nonlocal flush_count
            flush_count += 1
            if flush_count >= 4:
                raise RuntimeError("Database write failed")

        session.flush = AsyncMock(side_effect=flush_side_effect)

        request = _make_onboarding_request()

        with pytest.raises(RuntimeError, match="Database write failed"):
            await service.onboard_tenant(data=request)

        cognito.admin_delete_user.assert_awaited_once_with(request.admin_email)

    @pytest.mark.asyncio
    async def test_onboard_tenant_creates_admin_and_viewer_roles(
        self,
    ) -> None:
        service, session, _cognito, _org_service, _facility_service = _make_service()
        request = _make_onboarding_request()

        await service.onboard_tenant(data=request)

        added_objects = [call[0][0] for call in session.add.call_args_list]
        role_objects = [obj for obj in added_objects if type(obj).__name__ == "Role"]

        role_names = {role.name for role in role_objects}
        assert "TENANT_ADMIN" in role_names
        assert "VIEWER" in role_names

        for role in role_objects:
            assert role.is_system_role is True

    @pytest.mark.asyncio
    async def test_onboard_tenant_publishes_tenant_onboarded_event(
        self, _mock_event_publisher
    ) -> None:
        service, _session, _cognito, _org_service, _facility_service = _make_service()
        request = _make_onboarding_request()

        result = await service.onboard_tenant(data=request)

        _mock_event_publisher.assert_called_with(
            "TenantOnboarded",
            {
                "organization_id": str(result["organization_id"]),
                "facility_id": str(result["facility_id"]),
                "admin_user_id": str(result["admin_user_id"]),
                "email": "admin@test.com",
            },
        )

    @pytest.mark.asyncio
    async def test_onboard_tenant_geocoding_failure_continues_without_coordinates(
        self,
    ) -> None:
        service, _session, _cognito, _org_service, facility_service = _make_service()

        mock_facility = _make_mock_facility()
        mock_facility.is_geocoded = False
        mock_facility.latitude = None
        mock_facility.longitude = None
        facility_service.create_facility = AsyncMock(return_value=mock_facility)

        request = _make_onboarding_request()

        result = await service.onboard_tenant(data=request)

        assert "organization_id" in result
        assert "facility_id" in result
        facility_service.create_facility.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_onboard_tenant_cognito_cleanup_on_admin_user_creation_failure(
        self,
    ) -> None:
        service, session, cognito, _org_service, _facility_service = _make_service()

        flush_count = 0

        async def flush_side_effect():
            nonlocal flush_count
            flush_count += 1
            if flush_count >= 4:
                raise OSError("DB error after cognito create")

        session.flush = AsyncMock(side_effect=flush_side_effect)
        request = _make_onboarding_request()

        with pytest.raises(OSError, match="DB error after cognito create"):
            await service.onboard_tenant(data=request)

        cognito.admin_delete_user.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_onboard_tenant_cognito_cleanup_failure_logs_and_reraises(
        self,
    ) -> None:
        service, session, cognito, _org_service, _facility_service = _make_service()
        cognito.admin_delete_user = AsyncMock(
            side_effect=ExternalServiceError("cleanup failed", service_name="Cognito")
        )

        flush_count = 0

        async def flush_side_effect():
            nonlocal flush_count
            flush_count += 1
            if flush_count >= 4:
                raise RuntimeError("DB error")

        session.flush = AsyncMock(side_effect=flush_side_effect)
        request = _make_onboarding_request()

        with pytest.raises(ExternalServiceError, match="cleanup failed"):
            await service.onboard_tenant(data=request)

    @pytest.mark.asyncio
    async def test_onboard_tenant_extracts_cognito_sub_from_response(
        self, _mock_event_publisher
    ) -> None:
        service, session, cognito, _org_service, _facility_service = _make_service()
        cognito.admin_create_user = AsyncMock(
            return_value={
                "User": {
                    "Attributes": [
                        {"Name": "email", "Value": "admin@test.com"},
                        {"Name": "sub", "Value": "custom-sub-456"},
                    ]
                }
            }
        )
        request = _make_onboarding_request()

        await service.onboard_tenant(data=request)

        added_objects = [call[0][0] for call in session.add.call_args_list]
        user_objects = [obj for obj in added_objects if type(obj).__name__ == "User"]
        assert len(user_objects) == 1
        assert user_objects[0].cognito_sub == "custom-sub-456"


class TestGenerateTemporaryPassword:
    """Tests for _generate_temporary_password."""

    def test_password_has_correct_length(self) -> None:
        service, *_ = _make_service()
        password = service._generate_temporary_password()
        assert len(password) == 16

    def test_password_contains_all_required_character_types(self) -> None:
        service, *_ = _make_service()
        for _ in range(100):
            password = service._generate_temporary_password()
            assert any(c in string.ascii_lowercase for c in password)
            assert any(c in string.ascii_uppercase for c in password)
            assert any(c in string.digits for c in password)
            assert any(c in "!@#$%^&*" for c in password)

    def test_password_uses_only_allowed_characters(self) -> None:
        service, *_ = _make_service()
        allowed = set(string.ascii_letters + string.digits + "!@#$%^&*")
        for _ in range(50):
            password = service._generate_temporary_password()
            assert all(c in allowed for c in password)


class TestCognitoUsernameIsEmail:
    """Tests for Cognito username = email behavior."""

    @pytest.mark.asyncio
    async def test_cognito_create_called_with_email_as_username(self) -> None:
        service, _session, cognito, _org_service, _facility_service = _make_service()
        request = _make_onboarding_request()

        await service.onboard_tenant(data=request)

        cognito.admin_create_user.assert_awaited_once()
        call_kwargs = cognito.admin_create_user.call_args
        assert call_kwargs.kwargs["username"] == request.admin_username
        assert call_kwargs.kwargs["email"] == request.admin_email

    @pytest.mark.asyncio
    async def test_rollback_deletes_cognito_user_by_email(self) -> None:
        service, session, cognito, _org_service, _facility_service = _make_service()

        flush_count = 0

        async def flush_side_effect():
            nonlocal flush_count
            flush_count += 1
            if flush_count >= 4:
                raise RuntimeError("DB error")

        session.flush = AsyncMock(side_effect=flush_side_effect)
        request = _make_onboarding_request()

        with pytest.raises(RuntimeError, match="DB error"):
            await service.onboard_tenant(data=request)

        cognito.admin_delete_user.assert_awaited_once_with(request.admin_email)
