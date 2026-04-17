"""Tests for EventBridge event publisher."""

from unittest.mock import MagicMock, patch

from src.core.events.publisher import (
    _get_eventbridge_client,
    publish_event,
    reset_publisher,
)


class TestGetEventbridgeClient:
    """Tests for _get_eventbridge_client lazy initialization."""

    def setup_method(self):
        reset_publisher()

    def teardown_method(self):
        reset_publisher()

    @patch("src.core.events.publisher.get_settings")
    @patch("src.core.events.publisher._boto3")
    def test_creates_client_on_first_call(self, mock_boto3, mock_settings):
        mock_settings.return_value = MagicMock(aws_region="us-west-2")
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client

        result = _get_eventbridge_client()

        assert result is mock_client
        mock_boto3.client.assert_called_once_with(
            "events",
            region_name="us-west-2",
        )

    @patch("src.core.events.publisher.get_settings")
    @patch("src.core.events.publisher._boto3")
    def test_returns_cached_client_on_second_call(self, mock_boto3, mock_settings):
        mock_settings.return_value = MagicMock(aws_region="us-east-1")
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client

        first = _get_eventbridge_client()
        second = _get_eventbridge_client()

        assert first is second
        mock_boto3.client.assert_called_once()


class TestPublishEvent:
    """Tests for publish_event function."""

    def setup_method(self):
        reset_publisher()

    def teardown_method(self):
        reset_publisher()

    @patch("src.core.events.publisher._get_eventbridge_client")
    @patch("src.core.events.publisher.get_settings")
    def test_publishes_event_to_eventbridge(self, mock_settings, mock_get_client):
        mock_settings.return_value = MagicMock(
            eventbridge_bus_name="test-bus",
            aws_region="us-east-1",
        )
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        event_id = publish_event(
            event_name="UserCreated",
            payload={"user_id": "123"},
        )

        assert event_id is not None
        mock_client.put_events.assert_called_once()

    @patch("src.core.events.publisher._get_eventbridge_client")
    @patch("src.core.events.publisher.get_settings")
    def test_uses_configured_bus_name(self, mock_settings, mock_get_client):
        mock_settings.return_value = MagicMock(
            eventbridge_bus_name="my-custom-bus",
            aws_region="us-east-1",
        )
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        publish_event(event_name="Test", payload={})

        call_args = mock_client.put_events.call_args
        entries = call_args[1]["Entries"]
        assert entries[0]["EventBusName"] == "my-custom-bus"

    @patch("src.core.events.publisher._get_eventbridge_client")
    @patch("src.core.events.publisher.get_settings")
    def test_sets_detail_type_to_event_name(self, mock_settings, mock_get_client):
        mock_settings.return_value = MagicMock(
            eventbridge_bus_name="test-bus",
            aws_region="us-east-1",
        )
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        publish_event(event_name="TenantSuspended", payload={})

        call_args = mock_client.put_events.call_args
        entries = call_args[1]["Entries"]
        assert entries[0]["DetailType"] == "TenantSuspended"

    @patch("src.core.events.publisher._get_eventbridge_client")
    @patch("src.core.events.publisher.get_settings")
    def test_sets_source(self, mock_settings, mock_get_client):
        mock_settings.return_value = MagicMock(
            eventbridge_bus_name="test-bus",
            aws_region="us-east-1",
        )
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        publish_event(event_name="Test", payload={}, source="custom-source")

        call_args = mock_client.put_events.call_args
        entries = call_args[1]["Entries"]
        assert entries[0]["Source"] == "custom-source"

    @patch("src.core.events.publisher._get_eventbridge_client")
    @patch("src.core.events.publisher.get_settings")
    def test_returns_unique_event_ids(self, mock_settings, mock_get_client):
        mock_settings.return_value = MagicMock(
            eventbridge_bus_name="test-bus",
            aws_region="us-east-1",
        )
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        id1 = publish_event(event_name="E1", payload={})
        id2 = publish_event(event_name="E2", payload={})

        assert id1 != id2
