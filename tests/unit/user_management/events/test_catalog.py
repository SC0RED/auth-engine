"""Tests for event catalog definitions."""

from __future__ import annotations

from src.user_management.events.catalog import ALL_EVENTS


class TestCatalog:
    """Tests for event catalog."""

    def test_all_events_has_no_duplicates(self) -> None:
        assert len(ALL_EVENTS) == len(set(ALL_EVENTS))

    def test_all_events_are_strings(self) -> None:
        for event in ALL_EVENTS:
            assert isinstance(event, str)

    def test_all_events_count_matches_expected(self) -> None:
        assert len(ALL_EVENTS) == 23
