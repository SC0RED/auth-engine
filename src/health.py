"""Health check utilities for service monitoring.

This module provides a standardized health check pattern for services.
Health checks are essential for:
- Load balancer routing decisions
- Kubernetes liveness/readiness probes
- Service mesh health monitoring
- Operational dashboards

Design Patterns:
    - Strategy Pattern: Each dependency check is a separate function
    - Composite Pattern: Overall health aggregates individual checks

Usage:
    from src.health import create_health_response, HealthStatus

    # Simple health check
    @app.get("/health")
    def health_check() -> dict:
        return create_health_response()

    # With dependency checks
    @app.get("/health")
    async def health_check() -> dict:
        checks = {
            "database": check_database_health(),
            "cache": check_cache_health(),
        }
        return create_health_response(checks=checks)
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class HealthStatus(StrEnum):
    """Health check status values."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


@dataclass
class HealthCheck:
    """Result of a single health check.

    Attributes:
        name: Name of the checked component.
        status: Health status of the component.
        message: Optional message with details.
        latency_ms: Optional latency of the check in milliseconds.
    """

    name: str
    status: HealthStatus
    message: str | None = None
    latency_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON response."""
        result: dict[str, Any] = {
            "name": self.name,
            "status": self.status.value,
        }
        if self.message:
            result["message"] = self.message
        if self.latency_ms is not None:
            result["latency_ms"] = self.latency_ms
        return result


def _health_checks_factory() -> list[HealthCheck]:
    """Factory for empty health checks list (satisfies pyright strict mode)."""
    return []


def _timestamp_factory() -> str:
    """Factory for current UTC timestamp in ISO format."""
    return datetime.now(UTC).isoformat()


@dataclass
class HealthResponse:
    """Aggregated health check response.

    Attributes:
        status: Overall health status.
        checks: Individual component checks.
        timestamp: When the check was performed.
        version: Optional service version.
    """

    status: HealthStatus
    checks: list[HealthCheck] = field(default_factory=_health_checks_factory)
    timestamp: str = field(default_factory=_timestamp_factory)
    version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON response."""
        result: dict[str, Any] = {
            "status": self.status.value,
            "timestamp": self.timestamp,
        }
        if self.checks:
            result["checks"] = [check.to_dict() for check in self.checks]
        if self.version:
            result["version"] = self.version
        return result


def get_overall_status(checks: dict[str, HealthStatus]) -> HealthStatus:
    """Determine overall health status from individual checks.

    Args:
        checks: Dictionary of component name to health status.

    Returns:
        Overall health status based on aggregation rules:
        - HEALTHY: All checks are healthy
        - DEGRADED: At least one check is degraded, none unhealthy
        - UNHEALTHY: At least one check is unhealthy
    """
    if not checks:
        return HealthStatus.HEALTHY

    statuses = list(checks.values())

    if any(status == HealthStatus.UNHEALTHY for status in statuses):
        return HealthStatus.UNHEALTHY

    if any(status == HealthStatus.DEGRADED for status in statuses):
        return HealthStatus.DEGRADED

    return HealthStatus.HEALTHY


def create_health_response(
    checks: dict[str, HealthStatus] | None = None,
    *,
    version: str | None = None,
) -> dict[str, Any]:
    """Create a standardized health check response.

    Args:
        checks: Optional dictionary of component name to health status.
        version: Optional service version string.

    Returns:
        Dictionary suitable for JSON serialization as API response.

    Example:
        # Basic health check (no dependencies)
        response = create_health_response()
        # {"status": "healthy", "timestamp": "2024-01-15T10:30:00Z"}

        # With dependency checks
        response = create_health_response(
            checks={
                "database": HealthStatus.HEALTHY,
                "cache": HealthStatus.DEGRADED,
            },
            version="1.2.3",
        )
        # {"status": "degraded", "checks": [...], "version": "1.2.3", ...}
    """
    check_list: list[HealthCheck] = []
    if checks:
        for name, status in checks.items():
            check_list.append(HealthCheck(name=name, status=status))

    overall_status = get_overall_status(checks or {})

    response = HealthResponse(
        status=overall_status,
        checks=check_list,
        version=version,
    )

    return response.to_dict()


def create_health_check(
    name: str,
    status: HealthStatus,
    *,
    message: str | None = None,
    latency_ms: float | None = None,
) -> HealthCheck:
    """Create a health check result for a single component.

    Args:
        name: Name of the component being checked.
        status: Health status of the component.
        message: Optional message with details.
        latency_ms: Optional latency of the check in milliseconds.

    Returns:
        HealthCheck instance.

    Example:
        # Check database connectivity
        start = time.time()
        try:
            db.execute("SELECT 1")
            check = create_health_check(
                name="database",
                status=HealthStatus.HEALTHY,
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            check = create_health_check(
                name="database",
                status=HealthStatus.UNHEALTHY,
                message=str(e),
            )
    """
    return HealthCheck(
        name=name,
        status=status,
        message=message,
        latency_ms=latency_ms,
    )
