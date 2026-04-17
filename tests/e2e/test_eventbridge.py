"""E2E tests for real EventBridge event publishing.

Tests publish events to the real dev EventBridge bus and verify
no exceptions are raised and no entries fail.
"""

import os
import uuid

import pytest

from src.config import get_settings
from src.core.events.publisher import publish_event, reset_publisher

pytestmark = pytest.mark.e2e


@pytest.fixture(autouse=True)
def _configure_eventbridge(e2e_eventbridge_bus_name: str):
    """Set the EventBridge bus name and reset publisher state."""
    original = os.environ.get("EVENTBRIDGE_BUS_NAME", "")
    os.environ["EVENTBRIDGE_BUS_NAME"] = e2e_eventbridge_bus_name

    # Clear cached settings so publisher picks up the bus name
    get_settings.cache_clear()

    yield

    reset_publisher()
    if original:
        os.environ["EVENTBRIDGE_BUS_NAME"] = original
    else:
        os.environ.pop("EVENTBRIDGE_BUS_NAME", None)
    get_settings.cache_clear()


class TestEventBridgePublishing:
    """Test real EventBridge event publishing."""

    def test_publish_event_succeeds(self):
        """Publishing an event to the real bus should not raise."""
        event_id = publish_event(
            event_name="E2ETestEvent",
            payload={
                "test": True,
                "source": "e2e-test-suite",
                "organization_id": "e2e-test-org",
                "acted_by": "e2e-test-user",
                "ip_address": "127.0.0.1",
            },
        )

        assert event_id
        assert len(event_id) > 0

    def test_publish_event_returns_valid_event_id(self):
        """Event ID returned by publish_event should be a valid UUID string."""
        event_id = publish_event(
            event_name="E2ETestEventIdValidation",
            payload={
                "test": True,
                "source": "e2e-test-suite",
                "organization_id": "e2e-test-org",
                "acted_by": "e2e-test-user",
                "ip_address": "127.0.0.1",
            },
        )

        # Should be a valid UUID
        parsed = uuid.UUID(event_id)
        assert str(parsed) == event_id
