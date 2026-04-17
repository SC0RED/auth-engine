"""Tests for database engine factory."""

from unittest.mock import MagicMock, patch

import pytest

from src.core.database.engine import EngineState, get_engine, get_session_maker, reset_engine


@pytest.fixture(autouse=True)
def _reset_engine_state():
    """Reset engine state before and after each test."""
    reset_engine()
    yield
    reset_engine()


class TestEngineState:
    """Tests for EngineState dataclass."""

    def test_default_state_has_no_engine(self):
        state = EngineState()

        assert state.engine is None

    def test_default_state_has_no_session_maker(self):
        state = EngineState()

        assert state.session_maker is None


class TestGetEngine:
    """Tests for get_engine function."""

    @patch("src.core.database.engine.create_async_engine")
    @patch("src.core.database.engine.get_settings")
    def test_creates_engine_without_ssl_when_no_secret_arn(self, mock_settings, mock_create_engine):
        mock_settings.return_value = MagicMock(
            database_url="postgresql+asyncpg://user:pass@host/db",
            database_pool_size=10,
            database_max_overflow=5,
            database_secret_arn="",
        )
        mock_engine = MagicMock()
        mock_create_engine.return_value = mock_engine

        engine = get_engine()

        assert engine is mock_engine
        mock_create_engine.assert_called_once_with(
            url="postgresql+asyncpg://user:pass@host/db",
            pool_size=10,
            max_overflow=5,
            echo=False,
            connect_args={
                "server_settings": {
                    "app.is_internal": "true",
                    "app.current_tenant_id": "00000000-0000-0000-0000-000000000000",
                },
            },
        )

    @patch("src.core.database.engine.create_async_engine")
    @patch("src.core.database.engine.get_settings")
    def test_creates_engine_with_ssl_when_secret_arn_set(self, mock_settings, mock_create_engine):
        mock_settings.return_value = MagicMock(
            database_url="",
            database_pool_size=10,
            database_max_overflow=5,
            database_secret_arn="arn:aws:secretsmanager:us-east-1:123:secret:test",
        )
        mock_engine = MagicMock()
        mock_create_engine.return_value = mock_engine

        with patch("src.core.database.engine.get_database_url") as mock_get_url:
            mock_get_url.return_value = "postgresql+asyncpg://user:pass@aurora/db"
            engine = get_engine()

        assert engine is mock_engine
        call_kwargs = mock_create_engine.call_args.kwargs
        assert call_kwargs["connect_args"] == {
            "server_settings": {
                "app.is_internal": "true",
                "app.current_tenant_id": "00000000-0000-0000-0000-000000000000",
            },
            "ssl": True,
        }

    @patch("src.core.database.engine.create_async_engine")
    @patch("src.core.database.engine.get_settings")
    def test_returns_same_engine_on_second_call(self, mock_settings, mock_create_engine):
        mock_settings.return_value = MagicMock(
            database_url="postgresql+asyncpg://user:pass@host/db",
            database_pool_size=10,
            database_max_overflow=5,
            database_secret_arn="",
        )
        mock_engine = MagicMock()
        mock_create_engine.return_value = mock_engine

        engine1 = get_engine()
        engine2 = get_engine()

        assert engine1 is engine2
        mock_create_engine.assert_called_once()


class TestGetSessionMaker:
    """Tests for get_session_maker function."""

    @patch("src.core.database.engine.async_sessionmaker")
    @patch("src.core.database.engine.create_async_engine")
    @patch("src.core.database.engine.get_settings")
    def test_creates_session_maker_bound_to_engine(
        self, mock_settings, mock_create_engine, mock_sessionmaker
    ):
        mock_settings.return_value = MagicMock(
            database_url="postgresql+asyncpg://user:pass@host/db",
            database_pool_size=10,
            database_max_overflow=5,
            database_secret_arn="",
        )
        mock_engine = MagicMock()
        mock_create_engine.return_value = mock_engine
        mock_maker = MagicMock()
        mock_sessionmaker.return_value = mock_maker

        session_maker = get_session_maker()

        assert session_maker is mock_maker
        mock_sessionmaker.assert_called_once()

    @patch("src.core.database.engine.async_sessionmaker")
    @patch("src.core.database.engine.create_async_engine")
    @patch("src.core.database.engine.get_settings")
    def test_returns_same_session_maker_on_second_call(
        self, mock_settings, mock_create_engine, mock_sessionmaker
    ):
        mock_settings.return_value = MagicMock(
            database_url="postgresql+asyncpg://user:pass@host/db",
            database_pool_size=10,
            database_max_overflow=5,
            database_secret_arn="",
        )
        mock_create_engine.return_value = MagicMock()
        mock_maker = MagicMock()
        mock_sessionmaker.return_value = mock_maker

        maker1 = get_session_maker()
        maker2 = get_session_maker()

        assert maker1 is maker2
        mock_sessionmaker.assert_called_once()


class TestResetEngine:
    """Tests for reset_engine function."""

    @patch("src.core.database.engine.create_async_engine")
    @patch("src.core.database.engine.get_settings")
    def test_reset_clears_engine(self, mock_settings, mock_create_engine):
        mock_settings.return_value = MagicMock(
            database_url="postgresql+asyncpg://user:pass@host/db",
            database_pool_size=10,
            database_max_overflow=5,
            database_secret_arn="",
        )
        mock_create_engine.return_value = MagicMock()

        get_engine()
        reset_engine()

        # Next call should create a new engine
        mock_create_engine.reset_mock()
        get_engine()
        mock_create_engine.assert_called_once()
