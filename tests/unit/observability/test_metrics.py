"""Tests for CloudWatch metrics utilities."""

from unittest.mock import MagicMock, patch

import pytest

from src.observability.metrics import (
    DEFAULT_NAMESPACE,
    Metric,
    MetricUnit,
    _get_cloudwatch_client,
    create_metric,
    publish_metric,
    publish_metrics_batch,
)


class TestMetricUnit:
    """Tests for MetricUnit enum."""

    def test_count_value(self) -> None:
        """Test count unit value."""
        assert MetricUnit.UNIT_COUNT.value == "Count"

    def test_milliseconds_value(self) -> None:
        """Test milliseconds unit value."""
        assert MetricUnit.MILLISECONDS.value == "Milliseconds"

    def test_percent_value(self) -> None:
        """Test percent unit value."""
        assert MetricUnit.PERCENT.value == "Percent"


class TestMetric:
    """Tests for Metric dataclass."""

    def test_create_basic_metric(self) -> None:
        """Test creating a basic metric."""
        metric = Metric(name="TestMetric", value=1.0)

        assert metric.name == "TestMetric"
        assert metric.value == 1.0
        assert metric.unit == MetricUnit.UNIT_COUNT
        assert metric.dimensions == {}

    def test_create_metric_with_all_fields(self) -> None:
        """Test creating metric with all fields."""
        metric = Metric(
            name="Latency",
            value=150.5,
            unit=MetricUnit.MILLISECONDS,
            dimensions={"Endpoint": "/api"},
        )

        assert metric.name == "Latency"
        assert metric.value == 150.5
        assert metric.unit == MetricUnit.MILLISECONDS
        assert metric.dimensions == {"Endpoint": "/api"}

    def test_to_cloudwatch_format_basic(self) -> None:
        """Test converting basic metric to CloudWatch format."""
        metric = Metric(name="Count", value=5.0)
        result = metric.to_cloudwatch_format()

        assert result["MetricName"] == "Count"
        assert result["Value"] == 5.0
        assert result["Unit"] == "Count"
        assert "Timestamp" in result
        assert "Dimensions" not in result

    def test_to_cloudwatch_format_with_dimensions(self) -> None:
        """Test converting metric with dimensions to CloudWatch format."""
        metric = Metric(
            name="APILatency",
            value=100.0,
            unit=MetricUnit.MILLISECONDS,
            dimensions={"Method": "GET", "Path": "/health"},
        )
        result = metric.to_cloudwatch_format()

        assert result["MetricName"] == "APILatency"
        assert result["Unit"] == "Milliseconds"
        assert len(result["Dimensions"]) == 2

        dimension_names = [d["Name"] for d in result["Dimensions"]]
        assert "Method" in dimension_names
        assert "Path" in dimension_names


class TestCreateMetric:
    """Tests for create_metric function."""

    def test_create_basic_metric(self) -> None:
        """Test creating basic metric."""
        metric = create_metric(name="Requests", value=100)

        assert metric.name == "Requests"
        assert metric.value == 100
        assert metric.unit == MetricUnit.UNIT_COUNT

    def test_create_metric_with_unit(self) -> None:
        """Test creating metric with specific unit."""
        metric = create_metric(
            name="ResponseTime",
            value=45.5,
            unit=MetricUnit.MILLISECONDS,
        )

        assert metric.unit == MetricUnit.MILLISECONDS

    def test_create_metric_with_dimensions(self) -> None:
        """Test creating metric with dimensions."""
        metric = create_metric(
            name="Errors",
            value=5,
            dimensions={"Service": "api", "Environment": "prod"},
        )

        assert metric.dimensions["Service"] == "api"
        assert metric.dimensions["Environment"] == "prod"


class TestPublishMetric:
    """Tests for publish_metric function."""

    def test_publish_metric_success(self) -> None:
        """Test successful metric publication."""
        mock_client = MagicMock()

        publish_metric(
            name="TestMetric",
            value=1.0,
            client=mock_client,
        )

        mock_client.put_metric_data.assert_called_once()

    def test_publish_metric_with_dimensions(self) -> None:
        """Test publishing metric with dimensions."""
        mock_client = MagicMock()

        publish_metric(
            name="Latency",
            value=50.0,
            unit=MetricUnit.MILLISECONDS,
            dimensions={"Endpoint": "/api/users"},
            client=mock_client,
        )

        call_args = mock_client.put_metric_data.call_args
        metric_data = call_args.kwargs["MetricData"][0]

        assert metric_data["MetricName"] == "Latency"
        assert metric_data["Unit"] == "Milliseconds"

    def test_publish_metric_uses_default_namespace(self) -> None:
        """Test that default namespace is used."""
        mock_client = MagicMock()

        publish_metric(name="Test", value=1.0, client=mock_client)

        call_args = mock_client.put_metric_data.call_args
        assert call_args.kwargs["Namespace"] == DEFAULT_NAMESPACE

    def test_publish_metric_custom_namespace(self) -> None:
        """Test using custom namespace."""
        mock_client = MagicMock()

        publish_metric(
            name="Test",
            value=1.0,
            namespace="CustomNamespace",
            client=mock_client,
        )

        call_args = mock_client.put_metric_data.call_args
        assert call_args.kwargs["Namespace"] == "CustomNamespace"

    @patch("src.observability.metrics.logger")
    def test_publish_metric_logs_and_raises_on_exception(
        self,
        mock_logger: MagicMock,
    ) -> None:
        """Test that CloudWatch API exception is logged and re-raised."""
        mock_client = MagicMock()
        mock_client.put_metric_data.side_effect = Exception("API Error")

        with pytest.raises(Exception, match="API Error"):
            publish_metric(name="Test", value=1.0, client=mock_client)

        mock_logger.exception.assert_called_once()

    @patch("src.observability.metrics.logger")
    def test_publish_metric_without_boto3_logs_warning(
        self,
        mock_logger: MagicMock,
    ) -> None:
        """Test behavior when boto3 is not available."""
        # Reset the client holder to force re-checking boto3
        with (
            patch("src.observability.metrics._boto3", None),
            patch("src.observability.metrics._client_holder") as mock_holder,
        ):
            mock_holder.client = None
            publish_metric(name="Test", value=1.0)

        mock_logger.warning.assert_called_once()
        assert "boto3" in mock_logger.warning.call_args[0][0]


class TestGetCloudwatchClient:
    """Tests for _get_cloudwatch_client function."""

    def test_returns_cached_client(self) -> None:
        """Test cached client is returned when already set."""
        mock_client = MagicMock()
        with patch("src.observability.metrics._client_holder") as mock_holder:
            mock_holder.client = mock_client
            result = _get_cloudwatch_client()
        assert result is mock_client

    def test_creates_new_client_when_boto3_available(self) -> None:
        """Test new client is created when boto3 is available."""
        mock_boto3 = MagicMock()
        mock_cloudwatch_client = MagicMock()
        mock_boto3.client.return_value = mock_cloudwatch_client
        with (
            patch("src.observability.metrics._client_holder") as mock_holder,
            patch("src.observability.metrics._boto3", mock_boto3),
        ):
            mock_holder.client = None
            result = _get_cloudwatch_client()
        assert result is mock_cloudwatch_client
        mock_boto3.client.assert_called_once_with("cloudwatch")


class TestPublishMetricsBatch:
    """Tests for publish_metrics_batch function."""

    def test_publish_batch_returns_when_no_client_available(self) -> None:
        """Test batch publish returns gracefully when no client available."""
        metrics = [create_metric(name="Test", value=1.0)]
        with (
            patch("src.observability.metrics._boto3", None),
            patch("src.observability.metrics._client_holder") as mock_holder,
        ):
            mock_holder.client = None
            publish_metrics_batch(metrics)

    def test_publish_empty_batch(self) -> None:
        """Test publishing empty batch does nothing."""
        mock_client = MagicMock()
        publish_metrics_batch([], client=mock_client)
        mock_client.put_metric_data.assert_not_called()

    def test_publish_single_metric_batch(self) -> None:
        """Test publishing single metric in batch."""
        mock_client = MagicMock()
        metrics = [create_metric(name="Test", value=1.0)]

        publish_metrics_batch(metrics, client=mock_client)

        mock_client.put_metric_data.assert_called_once()

    def test_publish_multiple_metrics_batch(self) -> None:
        """Test publishing multiple metrics in batch."""
        mock_client = MagicMock()
        metrics = [
            create_metric(name="Requests", value=100),
            create_metric(name="Errors", value=5),
            create_metric(name="Latency", value=50.0, unit=MetricUnit.MILLISECONDS),
        ]

        publish_metrics_batch(metrics, client=mock_client)

        call_args = mock_client.put_metric_data.call_args
        assert len(call_args.kwargs["MetricData"]) == 3

    @patch("src.observability.metrics.logger")
    def test_publish_batch_logs_and_raises_on_exception(
        self,
        mock_logger: MagicMock,
    ) -> None:
        """Test that exception during batch publish is logged and re-raised."""
        mock_client = MagicMock()
        mock_client.put_metric_data.side_effect = Exception("API Error")
        metrics = [create_metric(name="Test", value=1.0)]

        with pytest.raises(Exception, match="API Error"):
            publish_metrics_batch(metrics, client=mock_client)

        mock_logger.exception.assert_called_once()
