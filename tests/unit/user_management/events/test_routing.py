"""Tests for event routing configuration."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.user_management.events import catalog
from src.user_management.events.routing import (
    AUDIT_LISTENER_EVENTS,
    EMAIL_LISTENER_EVENTS,
    SESSION_REVOCATION_LISTENER_EVENTS,
    get_event_pattern,
    validate_routing_coverage,
)


class TestValidateRoutingCoverage:
    """Tests for validate_routing_coverage function."""

    def test_passes_with_correct_configuration(self) -> None:
        validate_routing_coverage()

    def test_raises_when_audit_listener_missing_events(self) -> None:
        with (
            patch(
                "src.user_management.events.routing.AUDIT_LISTENER_EVENTS",
                AUDIT_LISTENER_EVENTS[:-1],
            ),
            pytest.raises(ValueError, match="Missing from audit listener"),
        ):
            validate_routing_coverage()

    def test_raises_when_audit_listener_has_extra_events(self) -> None:
        with (
            patch(
                "src.user_management.events.routing.AUDIT_LISTENER_EVENTS",
                [*AUDIT_LISTENER_EVENTS, "FakeEvent"],
            ),
            pytest.raises(ValueError, match="Extra in audit listener"),
        ):
            validate_routing_coverage()

    def test_raises_when_listener_has_duplicates(self) -> None:
        with (
            patch(
                "src.user_management.events.routing.EMAIL_LISTENER_EVENTS",
                [*EMAIL_LISTENER_EVENTS, EMAIL_LISTENER_EVENTS[0]],
            ),
            pytest.raises(ValueError, match="Duplicate events"),
        ):
            validate_routing_coverage()

    def test_raises_when_email_listener_has_invalid_events(self) -> None:
        with (
            patch(
                "src.user_management.events.routing.EMAIL_LISTENER_EVENTS",
                [*EMAIL_LISTENER_EVENTS, "NonExistentEvent"],
            ),
            pytest.raises(ValueError, match="Email listener has invalid events"),
        ):
            validate_routing_coverage()

    def test_raises_when_revocation_listener_has_invalid_events(self) -> None:
        with (
            patch(
                "src.user_management.events.routing.SESSION_REVOCATION_LISTENER_EVENTS",
                [*SESSION_REVOCATION_LISTENER_EVENTS, "NonExistentEvent"],
            ),
            pytest.raises(
                ValueError,
                match="Session revocation listener has invalid events",
            ),
        ):
            validate_routing_coverage()


class TestGetEventPattern:
    """Tests for get_event_pattern function."""

    def test_generates_correct_pattern_for_email_events(self) -> None:
        pattern = get_event_pattern(EMAIL_LISTENER_EVENTS)

        assert pattern["source"] == ["app.user-management"]
        assert pattern["detail-type"] == EMAIL_LISTENER_EVENTS

    def test_generates_correct_pattern_for_audit_events(self) -> None:
        pattern = get_event_pattern(AUDIT_LISTENER_EVENTS)

        assert len(pattern["detail-type"]) == len(catalog.ALL_EVENTS)


class TestRoutingConfiguration:
    """Tests for routing list correctness."""

    def test_audit_listener_covers_all_events(self) -> None:
        assert set(AUDIT_LISTENER_EVENTS) == set(catalog.ALL_EVENTS)

    def test_email_listener_is_subset_of_audit(self) -> None:
        assert set(EMAIL_LISTENER_EVENTS).issubset(set(AUDIT_LISTENER_EVENTS))

    def test_revocation_listener_is_subset_of_audit(self) -> None:
        assert set(SESSION_REVOCATION_LISTENER_EVENTS).issubset(
            set(AUDIT_LISTENER_EVENTS),
        )

    def test_no_duplicate_events_in_any_listener(self) -> None:
        for events in [
            AUDIT_LISTENER_EVENTS,
            EMAIL_LISTENER_EVENTS,
            SESSION_REVOCATION_LISTENER_EVENTS,
        ]:
            assert len(events) == len(set(events))
