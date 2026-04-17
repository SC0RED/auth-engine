"""Application configuration using Pydantic BaseSettings.

This module provides type-safe configuration with validation on startup.
All settings are loaded from environment variables - no .env files
(use 1Password for secrets management).

Usage:
    from src.config import get_settings

    settings = get_settings()
    print(settings.environment)
    print(settings.database_name)
"""

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    """Valid deployment environments."""

    DEVELOPMENT = "development"
    TESTING = "testing"
    DEMO = "demo"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    All required settings must be provided via environment variables.
    Optional settings have sensible defaults for development.

    Attributes:
        service_name: Name of this service for logging/tracing.
        environment: Deployment environment (development/testing/demo/production).
        aws_region: AWS region for service calls.
        database_secret_arn: ARN for Aurora credentials in Secrets Manager.
        database_host: Aurora cluster endpoint.
        database_port: Aurora cluster port.
        database_name: PostgreSQL database name.
        database_user: Database username for local development.
        database_password: Database password for local development.
        database_connection_pool_size: SQLAlchemy connection pool size.
        database_connection_max_overflow: SQLAlchemy max overflow connections.
        cognito_user_pool_id: Cognito User Pool ID for token validation.
        cognito_app_client_id: Cognito App Client ID.
        log_level: Logging level (DEBUG/INFO/WARNING/ERROR).
        enable_tracing: Whether to enable X-Ray tracing.
        enable_metrics: Whether to enable CloudWatch custom metrics.
        api_timeout_seconds: Timeout for API calls.
        max_batch_size: Maximum items in batch operations.
    """

    model_config = SettingsConfigDict(
        env_file=None,  # No .env files - use 1Password
        case_sensitive=False,
        extra="ignore",  # Ignore unknown environment variables
        str_strip_whitespace=True,  # Strip whitespace from string values
    )

    # Service identification
    service_name: str = Field(default="app-api", min_length=1)
    environment: Environment = Field(default=Environment.DEVELOPMENT)

    # AWS Configuration
    aws_region: str = Field(default="us-east-1", min_length=1)

    # Database Configuration
    database_secret_arn: str = Field(default="")
    database_host: str = Field(default="localhost")
    database_port: int = Field(default=5432, ge=1, le=65535)
    database_name: str = Field(default="app", min_length=1)
    database_user: str = Field(default="app_user")
    database_password: str = Field(default="")
    database_connection_pool_size: int = Field(default=5, ge=1, le=50)
    database_connection_max_overflow: int = Field(default=10, ge=0, le=50)

    # Auth Provider: "cognito" (default) or "local" (no AWS dependency)
    auth_provider: str = Field(default="cognito")

    # Cognito Configuration (only used when auth_provider=cognito)
    cognito_user_pool_id: str = Field(default="")
    cognito_app_client_id: str = Field(default="")

    # Logging
    log_level: str = Field(default="INFO")

    # Feature flags
    enable_tracing: bool = Field(default=False)
    enable_metrics: bool = Field(default=False)

    # Timeouts and limits
    api_timeout_seconds: int = Field(default=30, ge=1, le=300)
    max_batch_size: int = Field(default=100, ge=1, le=1000)

    # Database (Phase 1 - core engine)
    database_url: str = Field(default="")
    database_pool_size: int = Field(default=10, ge=1, le=50)
    database_max_overflow: int = Field(default=5, ge=0, le=20)

    cognito_region: str = Field(default="us-east-1")
    cognito_domain: str = Field(default="")

    # --- JWT ---
    jwt_secret_key: str = Field(default="")
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    jwt_refresh_token_expire_days: int = Field(default=7, ge=1, le=90)

    # --- Events ---
    eventbridge_bus_name: str = Field(default="app-events")

    # --- Email (SES) ---
    ses_from_address: str = Field(default="noreply@example.com")
    ses_region: str = Field(default="us-east-1")

    # --- Geocoding (AWS Location Service) ---
    geocode_place_index_name: str = Field(default="app-development-place-index")
    geocode_confidence_threshold: float = Field(default=0.8, ge=0.0, le=1.0)

    # --- User Management ---
    facility_access_inline_threshold: int = Field(default=20, ge=1, le=100)
    max_facilities_per_organization: int = Field(default=100, ge=1, le=10000)
    invitation_token_expire_hours: int = Field(default=72, ge=1, le=720)
    initial_admin_email: str = Field(default="")
    initial_admin_password: str = Field(default="")

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Validate log level is one of the allowed values."""
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper_value = value.upper()
        if upper_value not in allowed:
            error_message = f"log_level must be one of {allowed}, got '{value}'"
            raise ValueError(error_message)
        return upper_value

    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment == Environment.PRODUCTION

    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.environment == Environment.DEVELOPMENT


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance.

    Settings are loaded once and cached for the lifetime of the process.
    This ensures consistent configuration and avoids repeated parsing.

    Returns:
        Cached Settings instance.
    """
    return Settings()


def validate_startup_config() -> Settings:
    """Validate configuration on application startup.

    Call this function early in application initialization to fail fast
    if configuration is invalid. This ensures problems are caught at
    startup rather than at runtime.

    Returns:
        Validated Settings instance.

    Raises:
        pydantic.ValidationError: If configuration is invalid.

    Example:
        # In Lambda handler or app startup
        from src.config import validate_startup_config

        settings = validate_startup_config()  # Fails fast if invalid
    """
    return get_settings()
