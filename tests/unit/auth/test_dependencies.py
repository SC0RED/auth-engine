"""Tests for authentication dependencies."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.auth.dependencies import (
    fetch_user_claims,
    fetch_user_with_org_status,
    get_cognito_sub,
    get_current_user,
)
from src.auth.models import UserClaims
from src.exceptions import AuthenticationError


def _build_request_with_sub(sub: str) -> MagicMock:
    """Build a mock request with a Cognito sub claim."""
    mock_request = MagicMock()
    mock_request.scope = {
        "aws.event": {
            "requestContext": {
                "authorizer": {
                    "claims": {"sub": sub},
                },
            },
        },
    }
    return mock_request


def _build_mock_user(
    *,
    user_id=None,
    org_id=None,
    role_id=None,
    is_internal=False,
):
    """Build a mock User model instance."""
    mock_user = MagicMock()
    mock_user.id = user_id or uuid4()
    mock_user.email = "test@example.com"
    mock_user.username = "testuser"
    mock_user.organization_id = org_id
    mock_user.role_id = role_id
    mock_user.is_internal = is_internal
    mock_user.facility_access = []
    mock_user.authentication_provider = "native"
    return mock_user


class TestGetCognitoSub:
    """Tests for get_cognito_sub helper."""

    def test_extracts_sub_from_claims(self) -> None:
        """Test sub is extracted from API Gateway context."""
        request = _build_request_with_sub("user-123")
        assert get_cognito_sub(request) == "user-123"

    def test_raises_when_sub_missing(self) -> None:
        """Test AuthenticationError when sub claim is empty."""
        request = MagicMock()
        request.scope = {"aws.event": {}}

        with pytest.raises(AuthenticationError):
            get_cognito_sub(request)

    def test_raises_when_no_aws_event(self) -> None:
        """Test AuthenticationError when running without API Gateway."""
        request = MagicMock()
        request.scope = {}

        with pytest.raises(AuthenticationError):
            get_cognito_sub(request)


class TestFetchUserClaims:
    """Tests for fetch_user_claims DB lookup."""

    @pytest.mark.asyncio
    async def test_returns_claims_from_database(self) -> None:
        """Test user claims are built from DB user record."""
        user_id = uuid4()
        org_id = uuid4()
        role_id = uuid4()
        facility_id = str(uuid4())

        mock_user = _build_mock_user(
            user_id=user_id,
            org_id=org_id,
            role_id=role_id,
        )
        mock_user.facility_access = [facility_id]

        mock_row = MagicMock()
        mock_row.tuple.return_value = (mock_user, "VIEWER")
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = mock_row
        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        claims = await fetch_user_claims(mock_session, "cognito-sub-123")

        assert claims.sub == "cognito-sub-123"
        assert claims.user_id == user_id
        assert claims.organization_id == org_id
        assert claims.role_id == role_id
        assert claims.email == "test@example.com"
        assert claims.is_internal is False
        assert len(claims.facility_ids) == 1
        assert claims.has_all_facility_access is False

    @pytest.mark.asyncio
    async def test_admin_role_sets_has_all_facility_access(self) -> None:
        """Test TENANT_ADMIN role sets has_all_facility_access to True."""
        mock_user = _build_mock_user(org_id=uuid4())

        mock_row = MagicMock()
        mock_row.tuple.return_value = (mock_user, "TENANT_ADMIN")
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = mock_row
        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        claims = await fetch_user_claims(mock_session, "cognito-sub-admin")

        assert claims.has_all_facility_access is True

    @pytest.mark.asyncio
    async def test_raises_when_user_not_found(self) -> None:
        """Test AuthenticationError when no DB user matches sub."""
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = None
        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        with pytest.raises(AuthenticationError):
            await fetch_user_claims(mock_session, "unknown-sub")


class TestFetchUserWithOrgStatus:
    """Tests for fetch_user_with_org_status combined query."""

    @pytest.mark.asyncio
    async def test_returns_claims_and_active_org(self) -> None:
        """Test combined query returns claims and org status."""
        mock_user = _build_mock_user(org_id=uuid4())

        mock_row = MagicMock()
        mock_row.tuple.return_value = (mock_user, True, "VIEWER")
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = mock_row
        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        claims, org_is_active = await fetch_user_with_org_status(
            mock_session,
            "sub-123",
        )

        assert claims.sub == "sub-123"
        assert org_is_active is True
        assert claims.has_all_facility_access is False

    @pytest.mark.asyncio
    async def test_returns_none_org_status_for_internal_user(self) -> None:
        """Test internal user gets None for org_is_active."""
        mock_user = _build_mock_user(is_internal=True)

        mock_row = MagicMock()
        mock_row.tuple.return_value = (mock_user, None, None)
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = mock_row
        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        claims, org_is_active = await fetch_user_with_org_status(
            mock_session,
            "sub-456",
        )

        assert claims.is_internal is True
        assert org_is_active is None

    @pytest.mark.asyncio
    async def test_admin_role_sets_has_all_facility_access(self) -> None:
        """Test TENANT_ADMIN role sets has_all_facility_access via org status query."""
        mock_user = _build_mock_user(org_id=uuid4())

        mock_row = MagicMock()
        mock_row.tuple.return_value = (mock_user, True, "TENANT_ADMIN")
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = mock_row
        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        claims, org_is_active = await fetch_user_with_org_status(
            mock_session,
            "sub-admin",
        )

        assert claims.has_all_facility_access is True
        assert org_is_active is True

    @pytest.mark.asyncio
    async def test_raises_when_user_not_found(self) -> None:
        """Test AuthenticationError when no DB user matches sub."""
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = None
        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        with pytest.raises(AuthenticationError):
            await fetch_user_with_org_status(mock_session, "unknown-sub")


class TestGetCurrentUser:
    """Tests for get_current_user FastAPI dependency."""

    @pytest.mark.asyncio
    async def test_returns_cached_claims(self) -> None:
        """Test returns user_claims from request.state if cached."""
        cached_claims = UserClaims(
            sub="cached-sub",
            email="cached@example.com",
        )
        request = MagicMock()
        request.state.user_claims = cached_claims
        session = AsyncMock()

        result = await get_current_user(request, session)

        assert result.sub == "cached-sub"
        session.execute.assert_not_called()

    @pytest.mark.asyncio
    @patch("src.auth.dependencies.fetch_user_claims")
    @patch("src.auth.dependencies.get_cognito_sub")
    async def test_falls_back_to_db_lookup(
        self,
        mock_get_sub: MagicMock,
        mock_fetch: AsyncMock,
    ) -> None:
        """Test DB lookup when request.state has no cached claims."""
        mock_get_sub.return_value = "sub-456"
        expected_claims = UserClaims(
            sub="sub-456",
            email="user@example.com",
        )
        mock_fetch.return_value = expected_claims

        request = MagicMock(spec=[])
        request.state = MagicMock(spec=[])
        session = AsyncMock()

        result = await get_current_user(request, session)

        assert result.sub == "sub-456"
        mock_get_sub.assert_called_once_with(request)
        mock_fetch.assert_called_once_with(session, "sub-456")
