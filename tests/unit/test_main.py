"""Tests for the FastAPI application."""

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from src.main import app, handler


class TestRootEndpoint:
    """Tests for the root endpoint."""

    @patch("src.main.create_database_engine")
    def test_root_returns_ok_status(self, mock_engine: MagicMock) -> None:
        """Test root endpoint returns OK status."""
        mock_engine.return_value = AsyncMock()
        mock_engine.return_value.dispose = AsyncMock()
        with TestClient(app) as client:
            response = client.get("/")

        assert response.status_code == 200

    @patch("src.main.create_database_engine")
    def test_root_returns_expected_body(self, mock_engine: MagicMock) -> None:
        """Test root endpoint returns expected message."""
        mock_engine.return_value = AsyncMock()
        mock_engine.return_value.dispose = AsyncMock()
        with TestClient(app) as client:
            response = client.get("/")
            data = response.json()

        assert data["status"] == "ok"
        assert data["message"] == "API is running"

    @patch("src.main.create_database_engine")
    def test_root_logs_info_message(self, mock_engine: MagicMock) -> None:
        """Test root endpoint logs an info message."""
        mock_engine.return_value = AsyncMock()
        mock_engine.return_value.dispose = AsyncMock()
        with TestClient(app) as client, patch("src.main.logger") as mock_logger:
            client.get("/")

            mock_logger.info.assert_any_call("Root endpoint called")


class TestHealthEndpoint:
    """Tests for the health check endpoint."""

    @patch("src.main.create_database_engine")
    def test_health_returns_ok_status(self, mock_engine: MagicMock) -> None:
        """Test health endpoint returns 200 status."""
        engine = AsyncMock()
        engine.dispose = AsyncMock()
        mock_connection = AsyncMock()
        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_connection
        mock_context_manager.__aexit__.return_value = False
        engine.connect = MagicMock(return_value=mock_context_manager)
        mock_engine.return_value = engine
        with TestClient(app) as client:
            response = client.get("/health")

        assert response.status_code == 200

    @patch("src.main.create_database_engine")
    def test_health_returns_status_field(self, mock_engine: MagicMock) -> None:
        """Test health endpoint returns a status field."""
        engine = AsyncMock()
        engine.dispose = AsyncMock()
        mock_connection = AsyncMock()
        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_connection
        mock_context_manager.__aexit__.return_value = False
        engine.connect = MagicMock(return_value=mock_context_manager)
        mock_engine.return_value = engine
        with TestClient(app) as client:
            response = client.get("/health")
            data = response.json()

        assert "status" in data

    @patch("src.main.create_database_engine")
    def test_health_returns_unhealthy_when_database_fails(self, mock_engine: MagicMock) -> None:
        """Test health endpoint reports unhealthy when database connection fails."""
        engine = AsyncMock()
        engine.dispose = AsyncMock()
        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.side_effect = SQLAlchemyError("Connection refused")
        mock_context_manager.__aexit__.return_value = False
        engine.connect = MagicMock(return_value=mock_context_manager)
        mock_engine.return_value = engine
        with TestClient(app) as client:
            response = client.get("/health")
            data = response.json()

        assert response.status_code == 200
        database_check = data["checks"][0]
        assert database_check["name"] == "database"
        assert database_check["status"] == "unhealthy"

    @patch("src.main.create_database_engine")
    def test_health_returns_unhealthy_on_os_error(self, mock_engine: MagicMock) -> None:
        """Test health endpoint reports unhealthy on network OS error."""
        engine = AsyncMock()
        engine.dispose = AsyncMock()
        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.side_effect = OSError("Network unreachable")
        mock_context_manager.__aexit__.return_value = False
        engine.connect = MagicMock(return_value=mock_context_manager)
        mock_engine.return_value = engine
        with TestClient(app) as client:
            response = client.get("/health")
            data = response.json()

        assert response.status_code == 200
        database_check = data["checks"][0]
        assert database_check["name"] == "database"
        assert database_check["status"] == "unhealthy"


class TestAppConfiguration:
    """Tests for FastAPI app configuration."""

    def test_app_has_correct_title(self) -> None:
        """Test app has expected title."""
        assert app.title == "Application API"

    def test_app_has_correct_description(self) -> None:
        """Test app has expected description."""
        assert app.description == "Multi-tenant backend platform"

    def test_app_has_correct_version(self) -> None:
        """Test app has expected version."""
        assert app.version == "0.1.0"

    def test_app_has_logging_middleware(self) -> None:
        """Test app has logging middleware configured."""
        middleware_classes = [m.cls.__name__ for m in app.user_middleware]
        assert "LoggingMiddleware" in middleware_classes


class TestMangumHandler:
    """Tests for Lambda handler via Mangum."""

    def test_handler_is_callable(self) -> None:
        """Test that the Mangum handler is a callable."""
        assert callable(handler)
