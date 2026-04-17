"""Tests for email listener Lambda handler."""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from src.listeners.email.handler import (
    build_email_content,
    handler,
    send_ses_email,
)
from src.user_management.events import catalog


class TestEmailHandler:
    """Test email listener Lambda handler routing and error handling."""

    def _build_event(
        self,
        event_name: str,
        payload: dict,
    ) -> dict:
        """Build an EventBridge event envelope."""
        return {
            "detail": {
                "event_id": str(uuid4()),
                "event_name": event_name,
                "timestamp": "2025-01-01T00:00:00+00:00",
                "source": "app-api",
                "payload": payload,
            },
        }

    def test_handler_skips_non_email_event(self) -> None:
        """Test that non-email events are skipped."""
        event = self._build_event(
            event_name="TenantCreated",
            payload={"organization_id": str(uuid4())},
        )

        mock_context = MagicMock()

        with patch("src.listeners.email.handler._boto3") as mock_boto3:
            handler(event, mock_context)
            mock_boto3.client.assert_not_called()

    def test_handler_warns_when_no_recipient_email(self) -> None:
        """Test that missing recipient email logs warning and returns."""
        event = self._build_event(
            event_name=catalog.TENANT_ONBOARDED,
            payload={"organization_id": str(uuid4())},
        )

        mock_context = MagicMock()

        with (
            patch("src.listeners.email.handler._boto3"),
            patch("src.listeners.email.handler.logger") as mock_logger,
        ):
            handler(event, mock_context)

            mock_logger.warning.assert_called_once()
            assert "No recipient email" in mock_logger.warning.call_args[0][0]

    @pytest.mark.parametrize(
        ("event_name", "payload"),
        [
            (
                catalog.TENANT_ONBOARDED,
                {
                    "email": "admin@example.com",
                    "organization_id": str(uuid4()),
                    "facility_id": str(uuid4()),
                },
            ),
            (
                catalog.USER_INVITED,
                {
                    "email": "user@example.com",
                    "name": "Test User",
                    "invitation_token": "token-123",
                    "invitation_expires_at": "2025-02-01T00:00:00+00:00",
                },
            ),
            (
                catalog.PASSWORD_RESET_REQUESTED,
                {
                    "email": "user@example.com",
                    "user_id": str(uuid4()),
                },
            ),
            (
                catalog.USER_DEACTIVATED,
                {
                    "email": "user@example.com",
                    "user_id": str(uuid4()),
                    "deactivation_reason": "Policy violation",
                },
            ),
            (
                catalog.PASSWORD_CHANGED,
                {
                    "email": "user@example.com",
                    "user_id": str(uuid4()),
                    "changed_by": "self",
                },
            ),
            (
                catalog.TENANT_SUSPENDED,
                {
                    "email": "admin@example.com",
                    "organization_id": str(uuid4()),
                    "status": "suspended",
                    "suspension_reason": "Non-payment",
                },
            ),
            (
                catalog.TENANT_CHURNED,
                {
                    "email": "admin@example.com",
                    "organization_id": str(uuid4()),
                    "churn_reason": "No longer needed",
                },
            ),
        ],
        ids=[
            "tenant_onboarded",
            "user_invited",
            "password_reset_requested",
            "user_deactivated",
            "password_changed",
            "tenant_suspended",
            "tenant_churned",
        ],
    )
    def test_handler_sends_email_for_event(
        self,
        event_name: str,
        payload: dict,
    ) -> None:
        """Test that each email event type sends an email via SES."""
        event = self._build_event(event_name=event_name, payload=payload)
        mock_context = MagicMock()
        mock_ses_client = MagicMock()

        with (
            patch("src.listeners.email.handler._boto3") as mock_boto3,
            patch.dict(
                "os.environ",
                {
                    "SES_FROM_ADDRESS": "noreply@dev.app.io",
                    "SES_REGION": "us-east-1",
                    "SES_CONFIGURATION_SET": "dev-config-set",
                },
            ),
        ):
            mock_boto3.client.return_value = mock_ses_client

            handler(event, mock_context)

            mock_ses_client.send_email.assert_called_once()
            call_kwargs = mock_ses_client.send_email.call_args[1]
            assert call_kwargs["Source"] == "noreply@dev.app.io"
            assert call_kwargs["Destination"]["ToAddresses"] == [payload["email"]]
            assert call_kwargs["ConfigurationSetName"] == "dev-config-set"

    def test_handler_raises_on_config_error_mail_from_domain(self) -> None:
        """Test that MailFromDomainNotVerified is re-raised."""
        event = self._build_event(
            event_name=catalog.TENANT_ONBOARDED,
            payload={
                "email": "admin@example.com",
                "organization_id": str(uuid4()),
            },
        )

        mock_context = MagicMock()
        mock_ses_client = MagicMock()
        mock_ses_client.send_email.side_effect = ClientError(
            error_response={
                "Error": {"Code": "MailFromDomainNotVerified", "Message": "Bad domain"},
            },
            operation_name="SendEmail",
        )

        with (
            patch("src.listeners.email.handler._boto3") as mock_boto3,
            pytest.raises(ClientError),
        ):
            mock_boto3.client.return_value = mock_ses_client
            handler(event, mock_context)

    def test_handler_raises_on_config_error_configuration_set(self) -> None:
        """Test that ConfigurationSetDoesNotExist is re-raised."""
        event = self._build_event(
            event_name=catalog.USER_INVITED,
            payload={
                "email": "user@example.com",
                "name": "Test User",
                "invitation_token": "tok",
                "invitation_expires_at": "2025-02-01",
            },
        )

        mock_context = MagicMock()
        mock_ses_client = MagicMock()
        mock_ses_client.send_email.side_effect = ClientError(
            error_response={
                "Error": {
                    "Code": "ConfigurationSetDoesNotExist",
                    "Message": "Config set not found",
                },
            },
            operation_name="SendEmail",
        )

        with (
            patch("src.listeners.email.handler._boto3") as mock_boto3,
            pytest.raises(ClientError),
        ):
            mock_boto3.client.return_value = mock_ses_client
            handler(event, mock_context)

    def test_handler_does_not_raise_on_message_rejected(self) -> None:
        """Test that MessageRejected is logged but not re-raised."""
        event = self._build_event(
            event_name=catalog.TENANT_ONBOARDED,
            payload={
                "email": "bad@example.com",
                "organization_id": str(uuid4()),
            },
        )

        mock_context = MagicMock()
        mock_ses_client = MagicMock()
        mock_ses_client.send_email.side_effect = ClientError(
            error_response={
                "Error": {"Code": "MessageRejected", "Message": "Rejected"},
            },
            operation_name="SendEmail",
        )

        with (
            patch("src.listeners.email.handler._boto3") as mock_boto3,
            patch("src.listeners.email.handler.logger") as mock_logger,
        ):
            mock_boto3.client.return_value = mock_ses_client

            handler(event, mock_context)

            mock_logger.error.assert_called_once()
            assert "rejected" in mock_logger.error.call_args[0][0].lower()

    def test_handler_raises_on_transient_error(self) -> None:
        """Test that transient SES errors are re-raised for retry."""
        event = self._build_event(
            event_name=catalog.TENANT_ONBOARDED,
            payload={
                "email": "user@example.com",
                "organization_id": str(uuid4()),
            },
        )

        mock_context = MagicMock()
        mock_ses_client = MagicMock()
        mock_ses_client.send_email.side_effect = ClientError(
            error_response={
                "Error": {"Code": "Throttling", "Message": "Rate exceeded"},
            },
            operation_name="SendEmail",
        )

        with (
            patch("src.listeners.email.handler._boto3") as mock_boto3,
            pytest.raises(ClientError),
        ):
            mock_boto3.client.return_value = mock_ses_client
            handler(event, mock_context)


class TestBuildEmailContent:
    """Test email content template building."""

    @pytest.mark.parametrize(
        ("event_name", "expected_subject_substring"),
        [
            (catalog.TENANT_ONBOARDED, "Welcome"),
            (catalog.USER_INVITED, "invited"),
            (catalog.USER_DEACTIVATED, "Deactivated"),
            (catalog.PASSWORD_RESET_REQUESTED, "Password Reset"),
            (catalog.PASSWORD_CHANGED, "Password Changed"),
            (catalog.TENANT_SUSPENDED, "Suspended"),
            (catalog.TENANT_CHURNED, "Deactivated"),
        ],
        ids=[
            "tenant_onboarded",
            "user_invited",
            "user_deactivated",
            "password_reset",
            "password_changed",
            "tenant_suspended",
            "tenant_churned",
        ],
    )
    def test_build_email_content_returns_expected_subject(
        self,
        event_name: str,
        expected_subject_substring: str,
    ) -> None:
        """Test that each event type produces the expected subject line."""
        subject, body = build_email_content(event_name, {"email": "test@example.com"})
        assert expected_subject_substring in subject
        assert isinstance(body, str)
        assert len(body) > 0

    def test_build_email_content_returns_default_for_unknown_event(self) -> None:
        """Test that unknown events use the default template."""
        subject, body = build_email_content("UnknownEvent", {})
        assert "UnknownEvent" in subject
        assert "UnknownEvent" in body


class TestSendSesEmail:
    """Test SES email sending function."""

    @pytest.mark.asyncio
    async def test_send_ses_email_includes_configuration_set(self) -> None:
        """Test that configuration set is included when provided."""
        mock_ses_client = MagicMock()

        with patch("src.listeners.email.handler._boto3") as mock_boto3:
            mock_boto3.client.return_value = mock_ses_client

            await send_ses_email(
                recipient="user@example.com",
                subject="Test Subject",
                body="Test body",
                from_address="noreply@app.io",
                region="us-east-1",
                configuration_set="my-config-set",
            )

            mock_ses_client.send_email.assert_called_once()
            call_kwargs = mock_ses_client.send_email.call_args[1]
            assert call_kwargs["ConfigurationSetName"] == "my-config-set"
            assert call_kwargs["Source"] == "noreply@app.io"
            assert call_kwargs["Destination"]["ToAddresses"] == ["user@example.com"]

    @pytest.mark.asyncio
    async def test_send_ses_email_omits_configuration_set_when_empty(self) -> None:
        """Test that configuration set is omitted when empty string."""
        mock_ses_client = MagicMock()

        with patch("src.listeners.email.handler._boto3") as mock_boto3:
            mock_boto3.client.return_value = mock_ses_client

            await send_ses_email(
                recipient="user@example.com",
                subject="Test Subject",
                body="Test body",
                from_address="noreply@app.io",
                region="us-east-1",
                configuration_set="",
            )

            mock_ses_client.send_email.assert_called_once()
            call_kwargs = mock_ses_client.send_email.call_args[1]
            assert "ConfigurationSetName" not in call_kwargs
