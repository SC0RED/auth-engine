"""Tests for database session management and RLS context."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.auth.models import UserClaims
from src.core.database.session import (
    get_session,
    get_tenant_session,
    set_internal_context,
    set_tenant_context,
)


class TestSetTenantContext:
    """Tests for set_tenant_context function."""

    @pytest.mark.asyncio
    async def test_executes_set_local_with_tenant_id(self):
        session = AsyncMock()
        tenant_id = str(uuid4())

        await set_tenant_context(session, tenant_id=tenant_id)

        assert session.execute.call_count == 2
        # First call sets is_internal to false
        first_call_sql = str(session.execute.call_args_list[0][0][0])
        assert "app.is_internal" in first_call_sql
        assert "'false'" in first_call_sql
        # Second call sets the tenant ID
        second_call_sql = str(session.execute.call_args_list[1][0][0])
        assert "app.current_tenant_id" in second_call_sql

    @pytest.mark.asyncio
    async def test_passes_tenant_id_in_sql(self):
        session = AsyncMock()
        tenant_id = str(uuid4())

        await set_tenant_context(session, tenant_id=tenant_id)

        second_call_sql = str(session.execute.call_args_list[1][0][0])
        assert tenant_id in second_call_sql

    @pytest.mark.asyncio
    async def test_invalid_tenant_id_raises_value_error(self):
        session = AsyncMock()

        with pytest.raises(ValueError, match="Invalid tenant_id"):
            await set_tenant_context(session, tenant_id="not-a-uuid")

        session.execute.assert_not_called()


class TestSetInternalContext:
    """Tests for set_internal_context function."""

    @pytest.mark.asyncio
    async def test_executes_set_local_for_internal(self):
        session = AsyncMock()

        await set_internal_context(session)

        session.execute.assert_called_once()
        call_args = session.execute.call_args
        sql_text = str(call_args[0][0])
        assert "app.is_internal" in sql_text


class TestGetSession:
    """Tests for get_session dependency."""

    @pytest.mark.asyncio
    @patch("src.core.database.session.get_session_maker")
    async def test_yields_session_and_commits(self, mock_get_maker):
        mock_session = AsyncMock()
        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_session)
        mock_context.__aexit__ = AsyncMock(return_value=False)
        mock_maker = MagicMock(return_value=mock_context)
        mock_get_maker.return_value = mock_maker

        async for session in get_session():
            assert session is mock_session

        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    @patch("src.core.database.session.get_session_maker")
    async def test_rolls_back_on_exception(self, mock_get_maker):
        mock_session = AsyncMock()
        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_session)
        mock_context.__aexit__ = AsyncMock(return_value=False)
        mock_maker = MagicMock(return_value=mock_context)
        mock_get_maker.return_value = mock_maker

        generator = get_session()
        await generator.__anext__()

        with pytest.raises(ValueError, match="test error"):
            await generator.athrow(ValueError("test error"))

        mock_session.rollback.assert_called_once()
        mock_session.commit.assert_not_called()


class TestGetTenantSession:
    """Tests for get_tenant_session dependency."""

    @pytest.mark.asyncio
    @patch("src.core.database.session.set_internal_context")
    async def test_sets_internal_context_for_internal_user(self, mock_set_internal):
        """Test that internal users get is_internal flag set."""
        user = UserClaims(
            sub="user-123",
            email="admin@app.com",
            is_internal=True,
        )
        mock_session = AsyncMock()

        async for session in get_tenant_session(user, mock_session):
            assert session is mock_session

        mock_set_internal.assert_called_once_with(mock_session)

    @pytest.mark.asyncio
    @patch("src.core.database.session.set_tenant_context")
    async def test_sets_tenant_context_for_tenant_user(self, mock_set_tenant):
        """Test that tenant users get organization_id set."""
        org_id = uuid4()
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=org_id,
        )
        mock_session = AsyncMock()

        async for session in get_tenant_session(user, mock_session):
            assert session is mock_session

        mock_set_tenant.assert_called_once_with(
            mock_session,
            tenant_id=str(org_id),
        )

    @pytest.mark.asyncio
    @patch("src.core.database.session.set_tenant_context")
    @patch("src.core.database.session.set_internal_context")
    async def test_skips_context_when_no_organization(
        self,
        mock_set_internal,
        mock_set_tenant,
    ):
        """Test that users without organization_id skip context setting."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=None,
        )
        mock_session = AsyncMock()

        async for session in get_tenant_session(user, mock_session):
            assert session is mock_session

        mock_set_tenant.assert_not_called()
        mock_set_internal.assert_not_called()
