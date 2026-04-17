"""CloudWatch metrics utilities for custom business metrics.

This module provides a clean interface for publishing custom metrics
to CloudWatch. It handles batching, error handling, and provides
type-safe metric creation.

Design Patterns:
    - Factory Pattern: create_metric builds Metric objects
    - Strategy Pattern: Different metric units for different use cases

Usage:
    from src.observability.metrics import publish_metric, MetricUnit

    # Count metric
    publish_metric(
        name="OrdersProcessed",
        value=1,
        unit=MetricUnit.UNIT_COUNT,
        dimensions={"Environment": "production"},
    )

    # Latency metric
    publish_metric(
        name="APILatency",
        value=150.5,
        unit=MetricUnit.MILLISECONDS,
        dimensions={"Endpoint": "/api/orders"},
    )

AWS Integration:
    Metrics are published to CloudWatch under the default namespace.
    Ensure Lambda/EC2 has cloudwatch:PutMetricData permission.

Note:
    boto3 is imported lazily to support environments where it's not available.
    When boto3 is not installed, metric publication will log a warning and
    return False gracefully.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from types import ModuleType

# Module logger
logger = logging.getLogger(__name__)

# Default namespace for all application metrics
DEFAULT_NAMESPACE = "App"


class CloudWatchClientProtocol(Protocol):
    """Protocol for CloudWatch client interface (boto3 is optional dependency).

    Note: Uses **kwargs because boto3 uses PascalCase parameter names
    (Namespace, MetricData) which violate Python naming conventions.
    """

    def put_metric_data(self, **kwargs: Any) -> dict[str, Any]:
        """Put metric data to CloudWatch."""
        ...


# Optional boto3 import - None if not installed
_boto3: ModuleType | None = None
with contextlib.suppress(ImportError):
    import boto3 as _boto3


@dataclass
class ClientHolder:
    """Holds the cached CloudWatch client to avoid global statement."""

    client: CloudWatchClientProtocol | None = None


# Module-level state container (singleton pattern)
_client_holder = ClientHolder()


class MetricUnit(StrEnum):
    """CloudWatch metric units.

    Standard units supported by CloudWatch for metric data.
    """

    # Count
    UNIT_COUNT = "Count"
    COUNT_PER_SECOND = "Count/Second"

    # Time
    SECONDS = "Seconds"
    MILLISECONDS = "Milliseconds"
    MICROSECONDS = "Microseconds"

    # Size
    BYTES = "Bytes"
    KILOBYTES = "Kilobytes"
    MEGABYTES = "Megabytes"
    GIGABYTES = "Gigabytes"

    # Throughput
    BYTES_PER_SECOND = "Bytes/Second"
    KILOBYTES_PER_SECOND = "Kilobytes/Second"

    # Percentage
    PERCENT = "Percent"

    # None (for dimensionless metrics)
    NONE = "None"


def _string_dict_factory() -> dict[str, str]:
    """Factory for empty string dictionary (satisfies pyright strict mode)."""
    return {}


def _now_utc_factory() -> datetime:
    """Factory for current UTC datetime."""
    return datetime.now(UTC)


@dataclass
class Metric:
    """A single CloudWatch metric data point.

    Attributes:
        name: Metric name (e.g., "RequestCount", "Latency").
        value: Metric value.
        unit: Metric unit from MetricUnit enum.
        dimensions: Optional key-value pairs for metric dimensions.
        timestamp: When the metric was recorded.
    """

    name: str
    value: float
    unit: MetricUnit = MetricUnit.UNIT_COUNT
    dimensions: dict[str, str] = field(default_factory=_string_dict_factory)
    timestamp: datetime = field(default_factory=_now_utc_factory)

    def to_cloudwatch_format(self) -> dict[str, Any]:
        """Convert to CloudWatch PutMetricData format.

        Returns:
            Dictionary suitable for CloudWatch API.
        """
        metric_data: dict[str, Any] = {
            "MetricName": self.name,
            "Value": self.value,
            "Unit": self.unit.value,
            "Timestamp": self.timestamp,
        }

        if self.dimensions:
            metric_data["Dimensions"] = [
                {"Name": key, "Value": value} for key, value in self.dimensions.items()
            ]

        return metric_data


def _get_cloudwatch_client() -> CloudWatchClientProtocol | None:
    """Get or create CloudWatch client.

    Returns:
        CloudWatch client, or None if boto3 is not available.
    """
    if _client_holder.client is not None:
        return _client_holder.client

    if _boto3 is None:
        logger.warning("boto3 not available, CloudWatch metrics disabled")
        return None

    _client_holder.client = _boto3.client("cloudwatch")
    return _client_holder.client


def create_metric(
    name: str,
    value: float,
    *,
    unit: MetricUnit = MetricUnit.UNIT_COUNT,
    dimensions: dict[str, str] | None = None,
) -> Metric:
    """Create a metric data point.

    Args:
        name: Metric name following naming conventions.
        value: Metric value.
        unit: Metric unit (default: COUNT).
        dimensions: Optional dimensions for filtering/grouping.

    Returns:
        Metric instance ready for publishing.

    Example:
        metric = create_metric(
            name="UserSignups",
            value=1,
            unit=MetricUnit.UNIT_COUNT,
            dimensions={"Plan": "premium"},
        )
    """
    return Metric(
        name=name,
        value=value,
        unit=unit,
        dimensions=dimensions or {},
    )


def publish_metric(
    name: str,
    value: float,
    *,
    unit: MetricUnit = MetricUnit.UNIT_COUNT,
    dimensions: dict[str, str] | None = None,
    namespace: str = DEFAULT_NAMESPACE,
    client: CloudWatchClientProtocol | None = None,
) -> None:
    """Publish a single metric to CloudWatch.

    Logs warning if boto3 is unavailable. Raises exceptions on API failure.

    Args:
        name: Metric name.
        value: Metric value.
        unit: Metric unit.
        dimensions: Optional dimensions.
        namespace: CloudWatch namespace.
        client: Optional boto3 CloudWatch client (for testing).

    Example:
        # Simple counter
        publish_metric("PageViews", 1)

        # With dimensions
        publish_metric(
            name="APILatency",
            value=45.2,
            unit=MetricUnit.MILLISECONDS,
            dimensions={"Endpoint": "/health", "Method": "GET"},
        )
    """
    metric = create_metric(
        name=name,
        value=value,
        unit=unit,
        dimensions=dimensions,
    )

    effective_client = client or _get_cloudwatch_client()
    if effective_client is None:
        return

    try:
        effective_client.put_metric_data(
            Namespace=namespace,
            MetricData=[metric.to_cloudwatch_format()],
        )
    except Exception:
        logger.exception(
            "Failed to publish metric",
            extra={"extra_fields": {"metric_name": name}},
        )
        raise

    logger.debug(
        "Published metric",
        extra={
            "extra_fields": {
                "metric_name": name,
                "metric_value": value,
                "namespace": namespace,
            }
        },
    )


def publish_metrics_batch(
    metrics: list[Metric],
    *,
    namespace: str = DEFAULT_NAMESPACE,
    client: CloudWatchClientProtocol | None = None,
) -> None:
    """Publish multiple metrics in a single API call.

    CloudWatch allows up to 1000 metrics per PutMetricData call.
    This function handles batching automatically. Raises exceptions on API failure.

    Args:
        metrics: List of Metric instances to publish.
        namespace: CloudWatch namespace.
        client: Optional boto3 CloudWatch client.

    Example:
        metrics = [
            create_metric("Requests", 100),
            create_metric("Errors", 5),
            create_metric("Latency", 45.2, unit=MetricUnit.MILLISECONDS),
        ]
        publish_metrics_batch(metrics)
    """
    if not metrics:
        return

    effective_client = client or _get_cloudwatch_client()
    if effective_client is None:
        return

    # CloudWatch limit is 1000 metrics per call
    batch_size = 1000

    for i in range(0, len(metrics), batch_size):
        batch = metrics[i : i + batch_size]
        metric_data = [m.to_cloudwatch_format() for m in batch]

        try:
            effective_client.put_metric_data(
                Namespace=namespace,
                MetricData=metric_data,
            )
        except Exception:
            logger.exception(
                "Failed to publish metric batch",
                extra={"extra_fields": {"batch_size": len(batch)}},
            )
            raise
