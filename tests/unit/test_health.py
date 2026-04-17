"""Tests for health check utilities."""

from src.health import (
    HealthCheck,
    HealthResponse,
    HealthStatus,
    create_health_check,
    create_health_response,
    get_overall_status,
)


class TestHealthStatus:
    """Tests for HealthStatus enum."""

    def test_healthy_value(self) -> None:
        """Test healthy status value."""
        assert HealthStatus.HEALTHY.value == "healthy"

    def test_degraded_value(self) -> None:
        """Test degraded status value."""
        assert HealthStatus.DEGRADED.value == "degraded"

    def test_unhealthy_value(self) -> None:
        """Test unhealthy status value."""
        assert HealthStatus.UNHEALTHY.value == "unhealthy"


class TestHealthCheck:
    """Tests for HealthCheck dataclass."""

    def test_create_basic_check(self) -> None:
        """Test creating a basic health check."""
        check = HealthCheck(name="database", status=HealthStatus.HEALTHY)

        assert check.name == "database"
        assert check.status == HealthStatus.HEALTHY
        assert check.message is None
        assert check.latency_ms is None

    def test_create_check_with_all_fields(self) -> None:
        """Test creating a health check with all fields."""
        check = HealthCheck(
            name="cache",
            status=HealthStatus.DEGRADED,
            message="High latency",
            latency_ms=150.5,
        )

        assert check.name == "cache"
        assert check.status == HealthStatus.DEGRADED
        assert check.message == "High latency"
        assert check.latency_ms == 150.5

    def test_to_dict_basic(self) -> None:
        """Test converting basic check to dictionary."""
        check = HealthCheck(name="api", status=HealthStatus.HEALTHY)
        result = check.to_dict()

        assert result == {"name": "api", "status": "healthy"}

    def test_to_dict_with_all_fields(self) -> None:
        """Test converting full check to dictionary."""
        check = HealthCheck(
            name="database",
            status=HealthStatus.UNHEALTHY,
            message="Connection failed",
            latency_ms=5000.0,
        )
        result = check.to_dict()

        assert result["name"] == "database"
        assert result["status"] == "unhealthy"
        assert result["message"] == "Connection failed"
        assert result["latency_ms"] == 5000.0


class TestHealthResponse:
    """Tests for HealthResponse dataclass."""

    def test_create_basic_response(self) -> None:
        """Test creating a basic health response."""
        response = HealthResponse(status=HealthStatus.HEALTHY)

        assert response.status == HealthStatus.HEALTHY
        assert response.checks == []
        assert response.timestamp is not None
        assert response.version is None

    def test_create_response_with_checks(self) -> None:
        """Test creating response with checks."""
        checks = [
            HealthCheck(name="db", status=HealthStatus.HEALTHY),
            HealthCheck(name="cache", status=HealthStatus.DEGRADED),
        ]
        response = HealthResponse(
            status=HealthStatus.DEGRADED,
            checks=checks,
            version="1.0.0",
        )

        assert response.status == HealthStatus.DEGRADED
        assert len(response.checks) == 2
        assert response.version == "1.0.0"

    def test_to_dict_basic(self) -> None:
        """Test converting basic response to dictionary."""
        response = HealthResponse(status=HealthStatus.HEALTHY)
        result = response.to_dict()

        assert result["status"] == "healthy"
        assert "timestamp" in result
        assert "checks" not in result
        assert "version" not in result

    def test_to_dict_with_checks_and_version(self) -> None:
        """Test converting full response to dictionary."""
        checks = [HealthCheck(name="db", status=HealthStatus.HEALTHY)]
        response = HealthResponse(
            status=HealthStatus.HEALTHY,
            checks=checks,
            version="2.0.0",
        )
        result = response.to_dict()

        assert result["status"] == "healthy"
        assert result["version"] == "2.0.0"
        assert len(result["checks"]) == 1
        assert result["checks"][0]["name"] == "db"


class TestDetermineOverallStatus:
    """Tests for get_overall_status function."""

    def test_empty_checks_returns_healthy(self) -> None:
        """Test that empty checks return healthy."""
        result = get_overall_status({})
        assert result == HealthStatus.HEALTHY

    def test_all_healthy_returns_healthy(self) -> None:
        """Test that all healthy checks return healthy."""
        checks = {
            "db": HealthStatus.HEALTHY,
            "cache": HealthStatus.HEALTHY,
            "api": HealthStatus.HEALTHY,
        }
        result = get_overall_status(checks)
        assert result == HealthStatus.HEALTHY

    def test_one_degraded_returns_degraded(self) -> None:
        """Test that one degraded check returns degraded."""
        checks = {
            "db": HealthStatus.HEALTHY,
            "cache": HealthStatus.DEGRADED,
        }
        result = get_overall_status(checks)
        assert result == HealthStatus.DEGRADED

    def test_one_unhealthy_returns_unhealthy(self) -> None:
        """Test that one unhealthy check returns unhealthy."""
        checks = {
            "db": HealthStatus.HEALTHY,
            "cache": HealthStatus.UNHEALTHY,
        }
        result = get_overall_status(checks)
        assert result == HealthStatus.UNHEALTHY

    def test_unhealthy_takes_precedence_over_degraded(self) -> None:
        """Test that unhealthy takes precedence over degraded."""
        checks = {
            "db": HealthStatus.DEGRADED,
            "cache": HealthStatus.UNHEALTHY,
            "api": HealthStatus.HEALTHY,
        }
        result = get_overall_status(checks)
        assert result == HealthStatus.UNHEALTHY


class TestCreateHealthResponse:
    """Tests for create_health_response function."""

    def test_basic_response(self) -> None:
        """Test creating basic health response."""
        result = create_health_response()

        assert result["status"] == "healthy"
        assert "timestamp" in result

    def test_response_with_checks(self) -> None:
        """Test creating response with checks."""
        checks = {
            "database": HealthStatus.HEALTHY,
            "cache": HealthStatus.HEALTHY,
        }
        result = create_health_response(checks=checks)

        assert result["status"] == "healthy"
        assert len(result["checks"]) == 2

    def test_response_with_version(self) -> None:
        """Test creating response with version."""
        result = create_health_response(version="1.2.3")

        assert result["status"] == "healthy"
        assert result["version"] == "1.2.3"

    def test_response_status_aggregation(self) -> None:
        """Test that response status is aggregated correctly."""
        checks = {
            "db": HealthStatus.HEALTHY,
            "cache": HealthStatus.DEGRADED,
        }
        result = create_health_response(checks=checks)

        assert result["status"] == "degraded"


class TestCreateHealthCheck:
    """Tests for create_health_check function."""

    def test_create_basic_check(self) -> None:
        """Test creating basic health check."""
        check = create_health_check(name="api", status=HealthStatus.HEALTHY)

        assert check.name == "api"
        assert check.status == HealthStatus.HEALTHY

    def test_create_check_with_message(self) -> None:
        """Test creating health check with message."""
        check = create_health_check(
            name="database",
            status=HealthStatus.UNHEALTHY,
            message="Connection timeout",
        )

        assert check.message == "Connection timeout"

    def test_create_check_with_latency(self) -> None:
        """Test creating health check with latency."""
        check = create_health_check(
            name="cache",
            status=HealthStatus.HEALTHY,
            latency_ms=15.5,
        )

        assert check.latency_ms == 15.5
