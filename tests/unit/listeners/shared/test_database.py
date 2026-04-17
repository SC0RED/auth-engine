"""Tests for listener database utilities."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.listeners.shared.database import get_listener_session


class TestListenerDatabase:
    """Tests for listener database utilities."""

    @pytest.mark.asyncio
    @patch("src.listeners.shared.database.create_async_engine")
    @patch("src.listeners.shared.database.AsyncSession")
    @patch("src.listeners.shared.database.read_database_secret")
    @patch("src.listeners.shared.database.os.getenv")
    async def test_get_listener_session_creates_engine(
        self,
        mock_getenv: MagicMock,
        mock_read_secret: MagicMock,
        mock_session_class: MagicMock,
        mock_create_engine: MagicMock,
    ) -> None:
        """Verify session creation using Secrets Manager credentials."""
        mock_getenv.side_effect = lambda key, default=None: {
            "DATABASE_SECRET_ARN": "arn:aws:secretsmanager:us-east-1:123:secret:test",
            "AWS_REGION": "us-east-1",
            "DATABASE_HOST": "db.example.com",
            "DATABASE_PORT": "5432",
            "DATABASE_NAME": "app",
        }.get(key, default)
        mock_read_secret.return_value = {
            "username": "app_app",
            "password": "secret123",
        }
        mock_engine = MagicMock()
        mock_engine.dispose = AsyncMock()
        mock_create_engine.return_value = mock_engine

        mock_session = AsyncMock()
        mock_session.commit = AsyncMock()
        mock_session.rollback = AsyncMock()
        mock_session_class.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session_class.return_value.__aexit__ = AsyncMock(return_value=False)

        async with get_listener_session() as session:
            assert session is mock_session

        # Verify engine was created with correct settings
        mock_create_engine.assert_called_once()
        call_args = mock_create_engine.call_args
        url = call_args[0][0]
        assert "app_app" in url
        assert "secret123" in url
        assert "db.example.com" in url
        call_kwargs = call_args[1]
        assert call_kwargs["pool_size"] == 1
        assert call_kwargs["max_overflow"] == 0
        assert call_kwargs["connect_args"] == {
            "server_settings": {"app.is_internal": "true"},
        }

        # Verify engine was disposed
        mock_engine.dispose.assert_called_once()

    @pytest.mark.asyncio
    @patch("src.listeners.shared.database.os.getenv")
    async def test_get_listener_session_raises_when_no_secret_arn(
        self,
        mock_getenv: MagicMock,
    ) -> None:
        """Verify ValueError when DATABASE_SECRET_ARN is not set."""
        mock_getenv.return_value = None

        with pytest.raises(ValueError, match="DATABASE_SECRET_ARN environment variable not set"):
            async with get_listener_session():
                pass

    @pytest.mark.asyncio
    @patch("src.listeners.shared.database.create_async_engine")
    @patch("src.listeners.shared.database.AsyncSession")
    @patch("src.listeners.shared.database.read_database_secret")
    @patch("src.listeners.shared.database.os.getenv")
    async def test_get_listener_session_reads_from_secrets_manager(
        self,
        mock_getenv: MagicMock,
        mock_read_secret: MagicMock,
        mock_session_class: MagicMock,
        mock_create_engine: MagicMock,
    ) -> None:
        """Verify read_database_secret is called with correct ARN and region."""
        mock_getenv.side_effect = lambda key, default=None: {
            "DATABASE_SECRET_ARN": "arn:aws:secretsmanager:us-west-2:456:secret:prod",
            "AWS_REGION": "us-west-2",
            "DATABASE_HOST": "localhost",
            "DATABASE_PORT": "5432",
            "DATABASE_NAME": "app",
        }.get(key, default)
        mock_read_secret.return_value = {"username": "app", "password": "pw"}

        mock_engine = MagicMock()
        mock_engine.dispose = AsyncMock()
        mock_create_engine.return_value = mock_engine

        mock_session = AsyncMock()
        mock_session_class.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session_class.return_value.__aexit__ = AsyncMock(return_value=False)

        async with get_listener_session():
            pass

        mock_read_secret.assert_called_once_with(
            "arn:aws:secretsmanager:us-west-2:456:secret:prod",
            "us-west-2",
        )
