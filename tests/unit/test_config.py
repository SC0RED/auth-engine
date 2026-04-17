"""Tests for application configuration module."""

import pytest

from src.config import Environment, Settings, get_settings, validate_startup_config


class TestEnvironmentEnum:
    """Tests for Environment enum."""

    def test_environment_values(self) -> None:
        """Test Environment enum has expected values."""
        assert Environment.DEVELOPMENT.value == "development"
        assert Environment.TESTING.value == "testing"
        assert Environment.DEMO.value == "demo"
        assert Environment.PRODUCTION.value == "production"

    def test_environment_is_string_enum(self) -> None:
        """Test Environment enum values can be used as strings."""
        assert Environment.PRODUCTION == "production"
        assert Environment.DEVELOPMENT == "development"


class TestSettingsDefaults:
    """Tests for Settings default values."""

    @pytest.fixture(autouse=True)
    def clear_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Clear all settings-related environment variables before each test."""
        env_vars_to_clear = [
            "SERVICE_NAME",
            "ENVIRONMENT",
            "AWS_REGION",
            "AWS_DEFAULT_REGION",
            "DATABASE_SECRET_ARN",
            "DATABASE_HOST",
            "DATABASE_PORT",
            "DATABASE_NAME",
            "DATABASE_USER",
            "DATABASE_PASSWORD",
            "DATABASE_CONNECTION_POOL_SIZE",
            "DATABASE_CONNECTION_MAX_OVERFLOW",
            "COGNITO_USER_POOL_ID",
            "COGNITO_APP_CLIENT_ID",
            "LOG_LEVEL",
            "ENABLE_TRACING",
            "ENABLE_METRICS",
            "API_TIMEOUT_SECONDS",
            "MAX_BATCH_SIZE",
        ]
        for var in env_vars_to_clear:
            monkeypatch.delenv(var, raising=False)
            monkeypatch.delenv(var.lower(), raising=False)

    def test_default_service_name(self) -> None:
        """Test default service name."""
        settings = Settings()

        assert settings.service_name == "app-api"

    def test_default_environment(self) -> None:
        """Test default environment is development."""
        settings = Settings()

        assert settings.environment == Environment.DEVELOPMENT

    def test_default_aws_region(self) -> None:
        """Test default AWS region."""
        settings = Settings()

        assert settings.aws_region == "us-east-1"

    def test_default_database_settings(self) -> None:
        """Test default database configuration."""
        settings = Settings()

        assert settings.database_host == "localhost"
        assert settings.database_port == 5432
        assert settings.database_name == "app"
        assert settings.database_user == "app_user"
        assert settings.database_password == ""
        assert settings.database_secret_arn == ""
        assert settings.database_connection_pool_size == 5
        assert settings.database_connection_max_overflow == 10

    def test_default_cognito_settings(self) -> None:
        """Test default Cognito configuration."""
        settings = Settings()

        assert settings.cognito_user_pool_id == ""
        assert settings.cognito_app_client_id == ""

    def test_default_log_level(self) -> None:
        """Test default log level is INFO."""
        settings = Settings()

        assert settings.log_level == "INFO"

    def test_default_feature_flags(self) -> None:
        """Test default feature flags are disabled."""
        settings = Settings()

        assert settings.enable_tracing is False
        assert settings.enable_metrics is False

    def test_default_timeouts(self) -> None:
        """Test default timeout and batch size values."""
        settings = Settings()

        assert settings.api_timeout_seconds == 30
        assert settings.max_batch_size == 100


class TestSettingsCustomValues:
    """Tests for Settings with custom values."""

    @pytest.fixture(autouse=True)
    def clear_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Clear all settings-related environment variables before each test."""
        env_vars_to_clear = [
            "SERVICE_NAME",
            "ENVIRONMENT",
            "AWS_REGION",
            "AWS_DEFAULT_REGION",
            "DATABASE_SECRET_ARN",
            "DATABASE_HOST",
            "DATABASE_PORT",
            "DATABASE_NAME",
            "DATABASE_USER",
            "DATABASE_PASSWORD",
            "DATABASE_CONNECTION_POOL_SIZE",
            "DATABASE_CONNECTION_MAX_OVERFLOW",
            "COGNITO_USER_POOL_ID",
            "COGNITO_APP_CLIENT_ID",
            "LOG_LEVEL",
            "ENABLE_TRACING",
            "ENABLE_METRICS",
            "API_TIMEOUT_SECONDS",
            "MAX_BATCH_SIZE",
        ]
        for var in env_vars_to_clear:
            monkeypatch.delenv(var, raising=False)
            monkeypatch.delenv(var.lower(), raising=False)

    def test_custom_service_name(self) -> None:
        """Test setting custom service name."""
        settings = Settings(service_name="my-custom-service")

        assert settings.service_name == "my-custom-service"

    def test_custom_environment(self) -> None:
        """Test setting custom environment."""
        settings = Settings(environment=Environment.PRODUCTION)

        assert settings.environment == Environment.PRODUCTION

    def test_environment_from_string(self) -> None:
        """Test environment can be set from string value."""
        settings = Settings(environment="testing")

        assert settings.environment == Environment.TESTING

    def test_custom_aws_region(self) -> None:
        """Test setting custom AWS region."""
        settings = Settings(aws_region="eu-west-1")

        assert settings.aws_region == "eu-west-1"

    def test_custom_database_settings(self) -> None:
        """Test setting custom database configuration."""
        settings = Settings(
            database_host="aurora.example.com",
            database_port=5433,
            database_name="mydb",
            database_user="admin",
            database_password="secret",
        )

        assert settings.database_host == "aurora.example.com"
        assert settings.database_port == 5433
        assert settings.database_name == "mydb"
        assert settings.database_user == "admin"
        assert settings.database_password == "secret"

    def test_custom_cognito_settings(self) -> None:
        """Test setting custom Cognito configuration."""
        settings = Settings(
            cognito_user_pool_id="us-east-1_abc123",
            cognito_app_client_id="client-id-456",
        )

        assert settings.cognito_user_pool_id == "us-east-1_abc123"
        assert settings.cognito_app_client_id == "client-id-456"

    def test_custom_log_level(self) -> None:
        """Test setting custom log level."""
        settings = Settings(log_level="DEBUG")

        assert settings.log_level == "DEBUG"

    def test_custom_feature_flags(self) -> None:
        """Test enabling feature flags."""
        settings = Settings(enable_tracing=True, enable_metrics=True)

        assert settings.enable_tracing is True
        assert settings.enable_metrics is True

    def test_custom_timeouts(self) -> None:
        """Test setting custom timeout values."""
        settings = Settings(api_timeout_seconds=60, max_batch_size=500)

        assert settings.api_timeout_seconds == 60
        assert settings.max_batch_size == 500


class TestSettingsValidation:
    """Tests for Settings validation."""

    @pytest.fixture(autouse=True)
    def clear_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Clear all settings-related environment variables before each test."""
        env_vars_to_clear = [
            "SERVICE_NAME",
            "ENVIRONMENT",
            "AWS_REGION",
            "AWS_DEFAULT_REGION",
            "DATABASE_SECRET_ARN",
            "DATABASE_HOST",
            "DATABASE_PORT",
            "DATABASE_NAME",
            "DATABASE_USER",
            "DATABASE_PASSWORD",
            "DATABASE_CONNECTION_POOL_SIZE",
            "DATABASE_CONNECTION_MAX_OVERFLOW",
            "COGNITO_USER_POOL_ID",
            "COGNITO_APP_CLIENT_ID",
            "LOG_LEVEL",
            "ENABLE_TRACING",
            "ENABLE_METRICS",
            "API_TIMEOUT_SECONDS",
            "MAX_BATCH_SIZE",
        ]
        for var in env_vars_to_clear:
            monkeypatch.delenv(var, raising=False)
            monkeypatch.delenv(var.lower(), raising=False)

    def test_log_level_uppercase_conversion(self) -> None:
        """Test log level is converted to uppercase."""
        settings = Settings(log_level="debug")

        assert settings.log_level == "DEBUG"

    def test_log_level_mixed_case(self) -> None:
        """Test log level handles mixed case input."""
        settings = Settings(log_level="Warning")

        assert settings.log_level == "WARNING"

    def test_invalid_log_level_raises_error(self) -> None:
        """Test invalid log level raises validation error."""
        with pytest.raises(ValueError, match="log_level must be one of"):
            Settings(log_level="INVALID")

    def test_api_timeout_minimum(self) -> None:
        """Test api_timeout_seconds has minimum of 1."""
        with pytest.raises(ValueError):
            Settings(api_timeout_seconds=0)

    def test_api_timeout_maximum(self) -> None:
        """Test api_timeout_seconds has maximum of 300."""
        with pytest.raises(ValueError):
            Settings(api_timeout_seconds=301)

    def test_max_batch_size_minimum(self) -> None:
        """Test max_batch_size has minimum of 1."""
        with pytest.raises(ValueError):
            Settings(max_batch_size=0)

    def test_max_batch_size_maximum(self) -> None:
        """Test max_batch_size has maximum of 1000."""
        with pytest.raises(ValueError):
            Settings(max_batch_size=1001)

    def test_invalid_environment_raises_error(self) -> None:
        """Test invalid environment raises validation error."""
        with pytest.raises(ValueError):
            Settings(environment="invalid")

    def test_empty_service_name_raises_error(self) -> None:
        """Test empty service_name raises validation error."""
        with pytest.raises(ValueError):
            Settings(service_name="")

    def test_empty_aws_region_raises_error(self) -> None:
        """Test empty aws_region raises validation error."""
        with pytest.raises(ValueError):
            Settings(aws_region="")

    def test_empty_database_name_raises_error(self) -> None:
        """Test empty database_name raises validation error."""
        with pytest.raises(ValueError):
            Settings(database_name="")

    def test_database_port_range(self) -> None:
        """Test database_port has valid range."""
        with pytest.raises(ValueError):
            Settings(database_port=0)
        with pytest.raises(ValueError):
            Settings(database_port=70000)

    def test_whitespace_service_name_raises_error(self) -> None:
        """Test whitespace-only service_name raises validation error."""
        with pytest.raises(ValueError):
            Settings(service_name="   ")

    def test_whitespace_aws_region_raises_error(self) -> None:
        """Test whitespace-only aws_region raises validation error."""
        with pytest.raises(ValueError):
            Settings(aws_region="   ")


class TestSettingsProperties:
    """Tests for Settings computed properties."""

    @pytest.fixture(autouse=True)
    def clear_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Clear all settings-related environment variables before each test."""
        env_vars_to_clear = [
            "SERVICE_NAME",
            "ENVIRONMENT",
            "AWS_REGION",
            "AWS_DEFAULT_REGION",
            "DATABASE_SECRET_ARN",
            "DATABASE_HOST",
            "DATABASE_PORT",
            "DATABASE_NAME",
            "DATABASE_USER",
            "DATABASE_PASSWORD",
            "LOG_LEVEL",
            "ENABLE_TRACING",
            "ENABLE_METRICS",
            "API_TIMEOUT_SECONDS",
            "MAX_BATCH_SIZE",
        ]
        for var in env_vars_to_clear:
            monkeypatch.delenv(var, raising=False)
            monkeypatch.delenv(var.lower(), raising=False)

    def test_is_production_true_for_production(self) -> None:
        """Test is_production returns True for production environment."""
        settings = Settings(environment=Environment.PRODUCTION)

        assert settings.is_production is True

    def test_is_production_false_for_other_environments(self) -> None:
        """Test is_production returns False for non-production environments."""
        for env in [Environment.DEVELOPMENT, Environment.TESTING, Environment.DEMO]:
            settings = Settings(environment=env)
            assert settings.is_production is False

    def test_is_development_true_for_development(self) -> None:
        """Test is_development returns True for development environment."""
        settings = Settings(environment=Environment.DEVELOPMENT)

        assert settings.is_development is True

    def test_is_development_false_for_other_environments(self) -> None:
        """Test is_development returns False for non-development environments."""
        for env in [Environment.PRODUCTION, Environment.TESTING, Environment.DEMO]:
            settings = Settings(environment=env)
            assert settings.is_development is False


class TestGetSettings:
    """Tests for get_settings function."""

    @pytest.fixture(autouse=True)
    def clear_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Clear all settings-related environment variables before each test."""
        env_vars_to_clear = [
            "SERVICE_NAME",
            "ENVIRONMENT",
            "AWS_REGION",
            "AWS_DEFAULT_REGION",
            "DATABASE_SECRET_ARN",
            "DATABASE_HOST",
            "DATABASE_PORT",
            "DATABASE_NAME",
            "DATABASE_USER",
            "DATABASE_PASSWORD",
            "LOG_LEVEL",
            "ENABLE_TRACING",
            "ENABLE_METRICS",
            "API_TIMEOUT_SECONDS",
            "MAX_BATCH_SIZE",
        ]
        for var in env_vars_to_clear:
            monkeypatch.delenv(var, raising=False)
            monkeypatch.delenv(var.lower(), raising=False)

    def test_get_settings_returns_settings_instance(self) -> None:
        """Test get_settings returns a functional Settings instance."""
        get_settings.cache_clear()

        settings = get_settings()

        assert settings.service_name == "app-api"
        assert settings.environment == Environment.DEVELOPMENT

    def test_get_settings_returns_cached_instance(self) -> None:
        """Test get_settings returns same instance (cached)."""
        get_settings.cache_clear()

        settings1 = get_settings()
        settings2 = get_settings()

        assert settings1 is settings2

    def test_get_settings_cache_clear_returns_new_instance(self) -> None:
        """Test cache_clear allows getting new instance."""
        get_settings.cache_clear()
        settings1 = get_settings()

        get_settings.cache_clear()
        settings2 = get_settings()

        assert settings1 == settings2
        assert settings1 is not settings2


class TestValidateStartupConfig:
    """Tests for validate_startup_config function."""

    @pytest.fixture(autouse=True)
    def clear_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Clear all settings-related environment variables before each test."""
        env_vars_to_clear = [
            "SERVICE_NAME",
            "ENVIRONMENT",
            "AWS_REGION",
            "AWS_DEFAULT_REGION",
            "DATABASE_SECRET_ARN",
            "DATABASE_HOST",
            "DATABASE_PORT",
            "DATABASE_NAME",
            "DATABASE_USER",
            "DATABASE_PASSWORD",
            "LOG_LEVEL",
            "ENABLE_TRACING",
            "ENABLE_METRICS",
            "API_TIMEOUT_SECONDS",
            "MAX_BATCH_SIZE",
        ]
        for var in env_vars_to_clear:
            monkeypatch.delenv(var, raising=False)
            monkeypatch.delenv(var.lower(), raising=False)

    def test_validate_startup_config_returns_settings(self) -> None:
        """Test validate_startup_config returns a Settings instance."""
        get_settings.cache_clear()

        settings = validate_startup_config()

        assert settings.service_name == "app-api"
        assert settings.environment == Environment.DEVELOPMENT

    def test_validate_startup_config_uses_cached_settings(self) -> None:
        """Test validate_startup_config uses the same cached settings."""
        get_settings.cache_clear()

        settings1 = validate_startup_config()
        settings2 = get_settings()

        assert settings1 is settings2


class TestSettingsEnvironmentVariables:
    """Tests for Settings loading from environment variables."""

    @pytest.fixture(autouse=True)
    def clear_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Clear all settings-related environment variables before each test."""
        env_vars_to_clear = [
            "SERVICE_NAME",
            "ENVIRONMENT",
            "AWS_REGION",
            "AWS_DEFAULT_REGION",
            "DATABASE_SECRET_ARN",
            "DATABASE_HOST",
            "DATABASE_PORT",
            "DATABASE_NAME",
            "DATABASE_USER",
            "DATABASE_PASSWORD",
            "LOG_LEVEL",
            "ENABLE_TRACING",
            "ENABLE_METRICS",
            "API_TIMEOUT_SECONDS",
            "MAX_BATCH_SIZE",
        ]
        for var in env_vars_to_clear:
            monkeypatch.delenv(var, raising=False)
            monkeypatch.delenv(var.lower(), raising=False)

    def test_ignores_unknown_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test Settings ignores unknown environment variables."""
        monkeypatch.setenv("UNKNOWN_SETTING", "some-value")

        settings = Settings()

        assert settings.service_name == "app-api"
        assert settings.log_level == "INFO"

    def test_loads_service_name_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test service_name loaded from SERVICE_NAME env var."""
        monkeypatch.setenv("SERVICE_NAME", "env-service")

        settings = Settings()

        assert settings.service_name == "env-service"

    def test_loads_environment_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test environment loaded from ENVIRONMENT env var."""
        monkeypatch.setenv("ENVIRONMENT", "production")

        settings = Settings()

        assert settings.environment == Environment.PRODUCTION

    def test_loads_database_host_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test database_host loaded from DATABASE_HOST env var."""
        monkeypatch.setenv("DATABASE_HOST", "aurora.cluster.example.com")

        settings = Settings()

        assert settings.database_host == "aurora.cluster.example.com"

    def test_loads_log_level_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test log_level loaded from LOG_LEVEL env var."""
        monkeypatch.setenv("LOG_LEVEL", "error")

        settings = Settings()

        assert settings.log_level == "ERROR"

    def test_loads_boolean_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test boolean values loaded from env vars."""
        monkeypatch.setenv("ENABLE_TRACING", "true")
        monkeypatch.setenv("ENABLE_METRICS", "1")

        settings = Settings()

        assert settings.enable_tracing is True
        assert settings.enable_metrics is True

    def test_loads_integer_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test integer values loaded from env vars."""
        monkeypatch.setenv("API_TIMEOUT_SECONDS", "120")
        monkeypatch.setenv("MAX_BATCH_SIZE", "250")

        settings = Settings()

        assert settings.api_timeout_seconds == 120
        assert settings.max_batch_size == 250

    def test_case_insensitive_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test environment variables are case insensitive."""
        monkeypatch.setenv("service_name", "lowercase-service")

        settings = Settings()

        assert settings.service_name == "lowercase-service"
