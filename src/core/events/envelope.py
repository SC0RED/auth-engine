"""EventBridge event envelope schema.

Defines the standard envelope structure for all events published
to EventBridge. Every event includes metadata for tracing and auditing.

Usage:
    from src.core.events.envelope import build_event_envelope

    envelope = build_event_envelope(
        event_name="UserCreated",
        payload={"user_id": "123", "email": "user@example.com"},
    )
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from src.constants import SERVICE_NAME


class EventEnvelope(BaseModel):
    """Standard envelope for all EventBridge events.

    Attributes:
        event_id: Unique identifier for this event occurrence.
        event_name: Name of the event (e.g., "UserCreated", "TenantSuspended").
        timestamp: ISO 8601 timestamp when the event was created.
        source: Service that produced the event.
        payload: Event-specific data.
    """

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_name: str
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    source: str = Field(default=SERVICE_NAME)
    payload: dict[str, Any]


def build_event_envelope(
    event_name: str,
    payload: dict[str, Any],
    *,
    source: str = SERVICE_NAME,
) -> EventEnvelope:
    """Build a standard event envelope.

    Args:
        event_name: Name of the event.
        payload: Event-specific data.
        source: Service that produced the event.

    Returns:
        A populated EventEnvelope.
    """
    return EventEnvelope(
        event_name=event_name,
        payload=payload,
        source=source,
    )
