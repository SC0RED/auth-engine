"""Tests for database migration handler."""

from unittest.mock import MagicMock, patch

import pytest

from src.database.migration_handler import (
    build_alembic_config,
    create_app_user,
    handle_migration,
)


class TestBuildAlembicConfig:
    """Tests for build_alembic_config function."""

    @patch("src.database.migration_handler.get_database_url")
    @patch("src.database.migration_handler.get_settings")
    def test_builds_config_with_sync_url(
        self,
        mock_get_settings: MagicMock,
        mock_get_url: MagicMock,
    ) -> None:
        """Test Alembic config uses sync driver URL."""
        mock_get_url.return_value = "postgresql+asyncpg://user:pass@host:5432/db"

        config = build_alembic_config()

        sync_url = config.get_main_option("sqlalchemy.url")
        assert "+psycopg" in sync_url
        assert "+asyncpg" not in sync_url


class TestProvisionAppUser:
    """Tests for create_app_user function."""

    @patch.dict("os.environ", {}, clear=True)
    def test_skips_when_env_var_not_set(self) -> None:
        """Test create_app_user skips when APP_DATABASE_SECRET_ARN is not set."""
        create_app_user()

    @patch("src.database.migration_handler.create_engine")
    @patch("src.database.migration_handler.get_database_url")
    @patch("src.database.migration_handler.read_database_secret")
    @patch("src.database.migration_handler.get_settings")
    @patch.dict(
        "os.environ",
        {"APP_DATABASE_SECRET_ARN": "arn:aws:secretsmanager:us-east-1:123:secret:test"},
    )
    def test_provisions_app_user(
        self,
        mock_get_settings: MagicMock,
        mock_read_secret: MagicMock,
        mock_get_url: MagicMock,
        mock_create_engine: MagicMock,
    ) -> None:
        """Test create_app_user creates role and grants permissions."""
        mock_settings = MagicMock()
        mock_settings.aws_region = "us-east-1"
        mock_get_settings.return_value = mock_settings
        mock_read_secret.return_value = {"username": "app_app", "password": "secret123"}
        mock_get_url.return_value = "postgresql+asyncpg://admin:pass@host:5432/app"

        mock_connection = MagicMock()
        mock_engine = MagicMock()
        mock_engine.connect.return_value.__enter__ = MagicMock(return_value=mock_connection)
        mock_engine.connect.return_value.__exit__ = MagicMock(return_value=False)
        mock_create_engine.return_value = mock_engine

        create_app_user()

        mock_create_engine.assert_called_once_with(
            "postgresql+psycopg://admin:pass@host:5432/app",
        )
        # Verify SQL statements were executed
        assert mock_connection.execute.call_count >= 2
        mock_connection.commit.assert_called_once()
        mock_engine.dispose.assert_called_once()

    @patch("src.database.migration_handler.create_engine")
    @patch("src.database.migration_handler.get_database_url")
    @patch("src.database.migration_handler.read_database_secret")
    @patch("src.database.migration_handler.get_settings")
    @patch.dict(
        "os.environ",
        {"APP_DATABASE_SECRET_ARN": "arn:aws:secretsmanager:us-east-1:123:secret:test"},
    )
    def test_sets_password_from_secret(
        self,
        mock_get_settings: MagicMock,
        mock_read_secret: MagicMock,
        mock_get_url: MagicMock,
        mock_create_engine: MagicMock,
    ) -> None:
        """Test create_app_user sets password from the secret."""
        mock_settings = MagicMock()
        mock_settings.aws_region = "us-east-1"
        mock_get_settings.return_value = mock_settings
        mock_read_secret.return_value = {"username": "app_app", "password": "my-secret-pw"}
        mock_get_url.return_value = "postgresql+asyncpg://admin:pass@host:5432/app"

        mock_connection = MagicMock()
        mock_engine = MagicMock()
        mock_engine.connect.return_value.__enter__ = MagicMock(return_value=mock_connection)
        mock_engine.connect.return_value.__exit__ = MagicMock(return_value=False)
        mock_create_engine.return_value = mock_engine

        create_app_user()

        # Password is embedded as a literal in the SQL text (psycopg v3
        # does not support parameterized DDL like ALTER ROLE ... PASSWORD)
        found_password = False
        for call in mock_connection.execute.call_args_list:
            sql_text = str(call.args[0])
            if "my-secret-pw" in sql_text:
                found_password = True
        assert found_password


class TestMigrationHandler:
    """Tests for migration Lambda handler."""

    @patch("src.database.migration_handler.create_app_user")
    @patch("src.database.migration_handler.command")
    @patch("src.database.migration_handler.build_alembic_config")
    def test_upgrade_command(
        self,
        mock_build_config: MagicMock,
        mock_command: MagicMock,
        mock_provision: MagicMock,
    ) -> None:
        """Test handle_migration runs upgrade command."""
        mock_config = MagicMock()
        mock_build_config.return_value = mock_config

        result = handle_migration(
            {"command": "upgrade", "revision": "head"},
            MagicMock(),
        )

        mock_command.upgrade.assert_called_once_with(mock_config, "head")
        assert result["status"] == "success"
        assert result["command"] == "upgrade"

    @patch("src.database.migration_handler.create_app_user")
    @patch("src.database.migration_handler.command")
    @patch("src.database.migration_handler.build_alembic_config")
    def test_upgrade_calls_create_app_user(
        self,
        mock_build_config: MagicMock,
        mock_command: MagicMock,
        mock_provision: MagicMock,
    ) -> None:
        """Test handle_migration calls create_app_user after upgrade."""
        mock_build_config.return_value = MagicMock()

        handle_migration({"command": "upgrade", "revision": "head"}, MagicMock())

        mock_provision.assert_called_once()

    @patch("src.database.migration_handler.create_app_user")
    @patch("src.database.migration_handler.command")
    @patch("src.database.migration_handler.build_alembic_config")
    def test_downgrade_does_not_provision(
        self,
        mock_build_config: MagicMock,
        mock_command: MagicMock,
        mock_provision: MagicMock,
    ) -> None:
        """Test handle_migration does NOT call create_app_user on downgrade."""
        mock_build_config.return_value = MagicMock()

        handle_migration({"command": "downgrade", "revision": "-1"}, MagicMock())

        mock_command.downgrade.assert_called_once()
        mock_provision.assert_not_called()

    @patch("src.database.migration_handler.command")
    @patch("src.database.migration_handler.build_alembic_config")
    def test_downgrade_command(
        self,
        mock_build_config: MagicMock,
        mock_command: MagicMock,
    ) -> None:
        """Test handle_migration runs downgrade command."""
        mock_config = MagicMock()
        mock_build_config.return_value = mock_config

        result = handle_migration(
            {"command": "downgrade", "revision": "-1"},
            MagicMock(),
        )

        mock_command.downgrade.assert_called_once_with(mock_config, "-1")
        assert result["status"] == "success"

    @patch("src.database.migration_handler.command")
    @patch("src.database.migration_handler.build_alembic_config")
    def test_current_command(
        self,
        mock_build_config: MagicMock,
        mock_command: MagicMock,
    ) -> None:
        """Test handle_migration runs current command."""
        mock_config = MagicMock()
        mock_build_config.return_value = mock_config

        handle_migration({"command": "current"}, MagicMock())

        mock_command.current.assert_called_once_with(mock_config)

    @patch("src.database.migration_handler.build_alembic_config")
    def test_unknown_command_raises_error(
        self,
        mock_build_config: MagicMock,
    ) -> None:
        """Test handle_migration raises error for unknown command."""
        mock_build_config.return_value = MagicMock()

        with pytest.raises(ValueError, match="Unknown migration command"):
            handle_migration({"command": "invalid"}, MagicMock())

    @patch("src.database.migration_handler.create_app_user")
    @patch("src.database.migration_handler.command")
    @patch("src.database.migration_handler.build_alembic_config")
    def test_default_command_is_upgrade(
        self,
        mock_build_config: MagicMock,
        mock_command: MagicMock,
        mock_provision: MagicMock,
    ) -> None:
        """Test handle_migration defaults to upgrade when no command specified."""
        mock_config = MagicMock()
        mock_build_config.return_value = mock_config

        handle_migration({}, MagicMock())

        mock_command.upgrade.assert_called_once_with(mock_config, "head")
