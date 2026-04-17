"""EventBridge event publisher.

Provides a publish_event() function that sends events to an EventBridge
custom bus using the standard envelope format.

Design Patterns:
    - Adapter: Wraps boto3 EventBridge client
    - Singleton State: Module-level state holder (same as src/logging/logger.py)
    - Factory: Builds event envelope from parameters

Usage:
    from src.core.events.publisher import publish_event

    publish_event(
        event_name="UserCreated",
        payload={"user_id": "123", "organization_id": "org-456"},
    )
"""

from __future__ import annotations

import contextlib
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from src.config import get_settings
from src.constants import SERVICE_NAME
from src.core.events.envelope import build_event_envelope

# Optional boto3 import - None if not installed
_boto3: Any = None
with contextlib.suppress(ImportError):
    import boto3 as _boto3


class EventBridgeClientProtocol(Protocol):
    """Protocol for EventBridge client interface (boto3 is optional dependency)."""

    def put_events(self, **kwargs: Any) -> dict[str, Any]:
        """Put events to EventBridge."""
        ...


logger = logging.getLogger(__name__)


@dataclass
class PublisherState:
    """Holds the cached EventBridge client to avoid global statement."""

    client: EventBridgeClientProtocol | None = field(default=None)


_state = PublisherState()


def _get_eventbridge_client() -> EventBridgeClientProtocol:
    """Get or create the EventBridge client.

    Returns:
        The boto3 EventBridge client.
    """
    if _state.client is None:
        settings = get_settings()
        client: EventBridgeClientProtocol = _boto3.client(
            "events",
            region_name=settings.aws_region,
        )
        _state.client = client
        return client
    return _state.client


def publish_event(
    event_name: str,
    payload: dict[str, Any],
    *,
    source: str = SERVICE_NAME,
) -> str:
    """Publish an event to EventBridge.

    Builds a standard envelope and sends it to the configured EventBridge
    custom bus.

    Args:
        event_name: Name of the event (e.g., "UserCreated").
        payload: Event-specific data. Must include acted_by,
            ip_address, and organization_id for audit compliance.
        source: Service that produced the event.

    Returns:
        The event_id of the published event.
    """
    settings = get_settings()
    envelope = build_event_envelope(
        event_name=event_name,
        payload=payload,
        source=source,
    )

    # In local auth mode, log events instead of publishing to EventBridge
    if settings.auth_provider == "local":
        logger.info(
            "Event published (local mode — logged only)",
            extra={
                "extra_fields": {
                    "event_name": event_name,
                    "event_id": envelope.event_id,
                    "payload": payload,
                },
            },
        )
        return envelope.event_id

    client = _get_eventbridge_client()
    client.put_events(
        Entries=[
            {
                "Source": source,
                "DetailType": event_name,
                "Detail": json.dumps(envelope.model_dump()),
                "EventBusName": settings.eventbridge_bus_name,
            },
        ],
    )

    logger.info(
        "Event published",
        extra={
            "extra_fields": {
                "event_name": event_name,
                "event_id": envelope.event_id,
                "bus_name": settings.eventbridge_bus_name,
            },
        },
    )

    return envelope.event_id


def reset_publisher() -> None:
    """Reset the EventBridge client. Primarily for testing."""
    _state.client = None
