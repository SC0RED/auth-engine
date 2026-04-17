"""Tests for logging configuration."""

from src.logging import LoggingConfig
from src.logging.config import LogFormat, LogLevel, get_logging_config


class TestLoggingConfig:
    """Tests for LoggingConfig."""

    def test_default_values(self) -> None:
        """Test default configuration values."""
        config = LoggingConfig()

        assert config.log_level == LogLevel.INFO
        assert config.log_format == LogFormat.JSON
        assert config.service_name == "app"
        assert config.include_timestamp is True
        assert config.include_location is True

    def test_custom_values(self) -> None:
        """Test configuration with custom values."""
        config = LoggingConfig(
            log_level=LogLevel.DEBUG,
            log_format=LogFormat.HUMAN,
            service_name="my-service",
        )

        assert config.log_level == LogLevel.DEBUG
        assert config.log_format == LogFormat.HUMAN
        assert config.service_name == "my-service"


class TestLoggingConfigFromEnv:
    """Tests for loading config from environment."""

    def test_get_logging_config_returns_cached_instance(self) -> None:
        """Test get_logging_config returns cached instance."""

        # Clear cache first
        get_logging_config.cache_clear()

        config1 = get_logging_config()
        config2 = get_logging_config()

        assert config1 is config2
