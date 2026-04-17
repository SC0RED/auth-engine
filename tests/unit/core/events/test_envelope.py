"""Tests for event envelope schema."""

from src.core.events.envelope import EventEnvelope, build_event_envelope


class TestEventEnvelope:
    """Tests for EventEnvelope schema."""

    def test_creates_envelope_with_defaults(self):
        envelope = EventEnvelope(
            event_name="UserCreated",
            payload={"user_id": "123"},
        )

        assert envelope.event_name == "UserCreated"
        assert envelope.payload == {"user_id": "123"}
        assert envelope.source == "app"
        assert envelope.event_id is not None
        assert envelope.timestamp is not None

    def test_event_id_is_unique(self):
        envelope1 = EventEnvelope(event_name="E1", payload={})
        envelope2 = EventEnvelope(event_name="E2", payload={})

        assert envelope1.event_id != envelope2.event_id

    def test_custom_source(self):
        envelope = EventEnvelope(
            event_name="Test",
            payload={},
            source="custom-service",
        )

        assert envelope.source == "custom-service"

    def test_serializes_to_dict(self):
        envelope = EventEnvelope(
            event_name="FacilityCreated",
            payload={"facility_id": "fac-1", "organization_id": "org-1"},
        )
        result = envelope.model_dump()

        assert result["event_name"] == "FacilityCreated"
        assert "event_id" in result
        assert "timestamp" in result
        assert "source" in result
        assert "payload" in result


class TestBuildEventEnvelope:
    """Tests for build_event_envelope factory."""

    def test_builds_envelope(self):
        envelope = build_event_envelope(
            event_name="TenantCreated",
            payload={"tenant_id": "org-789"},
        )

        assert envelope.event_name == "TenantCreated"
        assert envelope.payload["tenant_id"] == "org-789"
        assert envelope.source == "app"

    def test_builds_envelope_with_custom_source(self):
        envelope = build_event_envelope(
            event_name="Test",
            payload={},
            source="other-service",
        )

        assert envelope.source == "other-service"
