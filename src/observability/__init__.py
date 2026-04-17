"""Observability utilities for monitoring and metrics.

This package provides utilities for:
- CloudWatch custom metrics publishing
- Metric aggregation and batching
- Standard metric naming conventions

Usage:
    from src.observability import publish_metric, MetricUnit

    # Publish a single metric
    publish_metric(
        name="RequestCount",
        value=1,
        unit=MetricUnit.UNIT_COUNT,
        dimensions={"Endpoint": "/api/users"},
    )
"""

from src.observability.metrics import (
    MetricUnit,
    create_metric,
    publish_metric,
)

__all__ = [
    "MetricUnit",
    "create_metric",
    "publish_metric",
]
