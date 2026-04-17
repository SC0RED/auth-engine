"""Tests for database engine module."""

from unittest.mock import MagicMock, patch

from src.config import Settings
from src.database.engine import (
    create_database_engine,
    get_database_url,
    read_database_secret,
)


class TestGetDatabaseUrl:
    """Tests for get_database_url function."""

    def test_local_url_without_secret_arn(self) -> None:
        """Test URL is built from direct credentials when no secret ARN."""
        settings = Settings(
            database_secret_arn="",
            database_host="localhost",
            database_port=5432,
            database_name="app",
            database_user="testuser",
            database_password="testpass",
        )

        url = get_database_url(settings)

        assert url == "postgresql+asyncpg://testuser:testpass@localhost:5432/app"

    def test_url_with_custom_host_and_port(self) -> None:
        """Test URL with custom host and port."""
        settings = Settings(
            database_secret_arn="",
            database_host="aurora.example.com",
            database_port=5433,
            database_name="mydb",
            database_user="admin",
            database_password="secret",
        )

        url = get_database_url(settings)

        assert url == "postgresql+asyncpg://admin:secret@aurora.example.com:5433/mydb"

    @patch("src.database.engine.read_database_secret")
    def test_url_from_secrets_manager(self, mock_read_secret: MagicMock) -> None:
        """Test URL is built from Secrets Manager when secret ARN is set."""
        mock_read_secret.return_value = {
            "username": "sm_user",
            "password": "sm_pass",
            "host": "aurora.cluster.example.com",
            "port": "5432",
            "dbname": "app",
        }

        settings = Settings(
            database_secret_arn="arn:aws:secretsmanager:us-east-1:123:secret:test",
            database_host="fallback-host",
        )

        url = get_database_url(settings)

        assert "sm_user" in url
        assert "sm_pass" in url
        assert "aurora.cluster.example.com" in url


class TestReadDatabaseSecret:
    """Tests for read_database_secret function."""

    @patch("src.database.engine.boto3.Session")
    def test_reads_secret_from_secrets_manager(self, mock_session_cls: MagicMock) -> None:
        """Test credentials are read from Secrets Manager."""
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client
        mock_client.get_secret_value.return_value = {
            "SecretString": '{"username": "admin", "password": "secret123"}',
        }

        result = read_database_secret(
            secret_arn="arn:aws:secretsmanager:us-east-1:123:secret:test",
            region="us-east-1",
        )

        assert result["username"] == "admin"
        assert result["password"] == "secret123"
        mock_session_cls.assert_called_once_with(region_name="us-east-1")
        mock_session.client.assert_called_once_with("secretsmanager")


class TestCreateDatabaseEngine:
    """Tests for create_database_engine function."""

    @patch("src.database.engine.create_async_engine")
    @patch("src.database.engine.get_database_url")
    def test_creates_engine_without_ssl_when_no_secret_arn(
        self,
        mock_get_url: MagicMock,
        mock_create_engine: MagicMock,
    ) -> None:
        """Test engine is created without SSL when no secret ARN (local dev)."""
        mock_get_url.return_value = "postgresql+asyncpg://user:pass@localhost/db"
        mock_create_engine.return_value = MagicMock()

        settings = Settings(database_secret_arn="")

        create_database_engine(settings)

        call_kwargs = mock_create_engine.call_args.kwargs
        assert call_kwargs["connect_args"] == {}

    @patch("src.database.engine.create_async_engine")
    @patch("src.database.engine.get_database_url")
    def test_creates_engine_with_ssl_when_secret_arn_set(
        self,
        mock_get_url: MagicMock,
        mock_create_engine: MagicMock,
    ) -> None:
        """Test engine enables SSL when database_secret_arn is set (AWS RDS)."""
        mock_get_url.return_value = "postgresql+asyncpg://user:pass@aurora/db"
        mock_create_engine.return_value = MagicMock()

        settings = Settings(
            database_secret_arn="arn:aws:secretsmanager:us-east-1:123:secret:test",
        )

        create_database_engine(settings)

        call_kwargs = mock_create_engine.call_args.kwargs
        assert call_kwargs["connect_args"] == {"ssl": True}

    @patch("src.database.engine.create_async_engine")
    @patch("src.database.engine.get_database_url")
    def test_creates_engine_with_pool_settings(
        self,
        mock_get_url: MagicMock,
        mock_create_engine: MagicMock,
    ) -> None:
        """Test engine uses pool settings from config."""
        mock_get_url.return_value = "postgresql+asyncpg://user:pass@localhost/db"
        mock_create_engine.return_value = MagicMock()

        settings = Settings(
            database_connection_pool_size=10,
            database_connection_max_overflow=20,
        )

        create_database_engine(settings)

        call_kwargs = mock_create_engine.call_args.kwargs
        assert call_kwargs["pool_size"] == 10
        assert call_kwargs["max_overflow"] == 20
        assert call_kwargs["pool_pre_ping"] is True

    @patch("src.database.engine.create_async_engine")
    @patch("src.database.engine.get_database_url")
    def test_returns_async_engine(
        self,
        mock_get_url: MagicMock,
        mock_create_engine: MagicMock,
    ) -> None:
        """Test that the function returns the created engine."""
        mock_get_url.return_value = "postgresql+asyncpg://user:pass@localhost/db"
        expected_engine = MagicMock()
        mock_create_engine.return_value = expected_engine

        settings = Settings()

        result = create_database_engine(settings)

        assert result is expected_engine
