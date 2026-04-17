"""Email listener Lambda handler.

Subscribes to user lifecycle and tenant events, sending notification emails
via AWS SES.

Handles:
- TenantOnboarded: Welcome email to organization admin after onboarding completes
- UserInvited: Invitation email with signup link
- UserDeactivated: Account deactivated notification
- PasswordResetRequested: Password reset link
- PasswordChanged: Password change confirmation
- TenantSuspended: Tenant suspension notice
- TenantChurned: Tenant churn notification

Usage:
    This is the entry point for the Lambda function. The Lambda configuration
    should set:
    - Handler: src.listeners.email.handler.handler
    - SES_FROM_ADDRESS: Sender email address
    - SES_REGION: AWS region for SES
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from src.core.events.listener import create_listener_handler
from src.logging import get_logger
from src.user_management.events import catalog

_boto3: Any = None
try:
    import boto3 as _boto3
except ImportError as error:
    raise ImportError(
        "boto3 is required for email operations. Install with: pip install boto3"
    ) from error

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.logging.adapters.lambda_adapter import LambdaContext

logger = get_logger(__name__)


# Event types that trigger email notifications (from catalog)
EMAIL_EVENTS = {
    catalog.TENANT_ONBOARDED,
    catalog.USER_INVITED,
    catalog.USER_DEACTIVATED,
    catalog.PASSWORD_RESET_REQUESTED,
    catalog.PASSWORD_CHANGED,
    catalog.TENANT_SUSPENDED,
    catalog.TENANT_CHURNED,
}


@create_listener_handler(service_name="email")
async def handler(event_detail: dict[str, Any], _context: LambdaContext) -> None:
    """Process email notification events.

    Routes events to appropriate email templates and sends via SES.

    Args:
        event_detail: EventBridge event detail (contains the envelope).
        _context: Lambda context object.

    Raises:
        Exception: On transient SES errors (EventBridge will retry).
        Does not raise on permanent SES errors (logs and continues).
    """
    event_name = event_detail.get("event_name", "unknown")
    payload = event_detail.get("payload", {})

    # Only process events that require email notifications
    if event_name not in EMAIL_EVENTS:
        logger.debug(f"Skipping email for event {event_name}")
        return

    # Extract common email fields from payload
    recipient_email = payload.get("email")
    if not recipient_email:
        logger.warning(
            f"No recipient email in {event_name} event",
            extra={"extra_fields": {"event_name": event_name}},
        )
        return

    # Get SES configuration from environment
    from_address = os.getenv("SES_FROM_ADDRESS", "noreply@example.com")
    region = os.getenv("SES_REGION", "us-east-1")
    configuration_set = os.getenv("SES_CONFIGURATION_SET", "")

    # Build email content based on event type
    subject, body = build_email_content(event_name, payload)

    # Send email via SES
    try:
        await send_ses_email(
            recipient=recipient_email,
            subject=subject,
            body=body,
            from_address=from_address,
            region=region,
            configuration_set=configuration_set,
        )

        logger.info(
            f"Email sent for {event_name}",
            extra={
                "extra_fields": {
                    "event_name": event_name,
                    "recipient": recipient_email,
                },
            },
        )

    except ClientError as error:
        error_code = error.response.get("Error", {}).get("Code", "")

        # Infrastructure config errors — raise so they hit DLQ + alarm
        if error_code in {
            "MailFromDomainNotVerified",
            "ConfigurationSetDoesNotExist",
        }:
            logger.error(
                f"SES configuration error for {event_name}: {error_code}",
                exc_info=True,
                extra={
                    "extra_fields": {
                        "event_name": event_name,
                        "recipient": recipient_email,
                        "error_code": error_code,
                    },
                },
            )
            raise

        # Message-level permanent errors (do not retry)
        if error_code == "MessageRejected":
            logger.error(
                f"SES rejected message for {event_name}: {error_code}",
                exc_info=True,
                extra={
                    "extra_fields": {
                        "event_name": event_name,
                        "recipient": recipient_email,
                        "error_code": error_code,
                    },
                },
            )
            return

        # Transient errors (retry via EventBridge)
        logger.warning(
            f"Transient SES error for {event_name}: {error_code}",
            extra={
                "extra_fields": {
                    "event_name": event_name,
                    "recipient": recipient_email,
                    "error_code": error_code,
                },
            },
        )
        raise  # Re-raise for EventBridge retry


def build_email_content(event_name: str, payload: dict[str, Any]) -> tuple[str, str]:
    """Build email subject and body based on event type.

    Args:
        event_name: Name of the event.
        payload: Event payload containing data for email template.

    Returns:
        Tuple of (subject, body) strings.
    """
    # Email template builders by event type
    templates: dict[str, Callable[[dict[str, Any]], tuple[str, str]]] = {
        catalog.TENANT_ONBOARDED: lambda p: (
            "Welcome to the Platform",
            f"Your organization has been successfully onboarded successfully!\n\n"
            f"Organization ID: {p.get('organization_id', '')}\n"
            f"Facility ID: {p.get('facility_id', '')}\n\n"
            "You can now log in and start using the platform.",
        ),
        catalog.USER_INVITED: lambda p: (
            "You've been invited to join the platform",
            f"You have been invited to join the platform.\n\n"
            f"Email: {p.get('email', '')}\n"
            f"Name: {p.get('name', '')}\n\n"
            f"Invitation token: {p.get('invitation_token', '')}\n"
            f"Expires at: {p.get('invitation_expires_at', '')}\n\n"
            "Please accept your invitation to activate your account.",
        ),
        catalog.USER_DEACTIVATED: lambda p: (
            "Your Account Has Been Deactivated",
            f"Your account (User ID: {p.get('user_id', '')}) has been deactivated.\n\n"
            f"Reason: {p.get('deactivation_reason', 'No reason provided')}\n\n"
            "Please contact your administrator for more information.",
        ),
        catalog.PASSWORD_RESET_REQUESTED: lambda p: (
            "Password Reset Request",
            f"You requested a password reset for your account.\n\n"
            f"Email: {p.get('email', '')}\n\n"
            "A verification code has been sent to your email by our identity provider. "
            "Use that code to complete the password reset.\n\n"
            "If you did not request this, please ignore this email.",
        ),
        catalog.PASSWORD_CHANGED: lambda p: (
            "Password Changed Successfully",
            f"Your password has been changed successfully.\n\n"
            f"User ID: {p.get('user_id', '')}\n"
            f"Changed by: {p.get('changed_by', 'self')}\n\n"
            "If you did not make this change, please contact support immediately.",
        ),
        catalog.TENANT_SUSPENDED: lambda p: (
            "Organization Suspended",
            f"Your organization (ID: {p.get('organization_id', '')}) has been suspended.\n\n"
            f"Status: {p.get('status', '')}\n"
            f"Reason: {p.get('suspension_reason', 'No reason provided')}\n\n"
            "Please contact support for assistance.",
        ),
        catalog.TENANT_CHURNED: lambda p: (
            "Organization Deactivated",
            f"Your organization (ID: {p.get('organization_id', '')}) has been deactivated.\n\n"
            f"Reason: {p.get('churn_reason', 'No reason provided')}\n\n"
            "We're sorry to see you go. Your data will be retained according to our "
            "retention policy.",
        ),
    }

    # Get template or use default
    def build_default_template(_: dict[str, Any]) -> tuple[str, str]:
        return (
            f"Platform Notification: {event_name}",
            f"This is a notification from the platform regarding {event_name}.",
        )

    template = templates.get(event_name, build_default_template)

    return template(payload)


async def send_ses_email(
    recipient: str,
    subject: str,
    body: str,
    from_address: str,
    region: str,
    configuration_set: str = "",
) -> None:
    """Send email via AWS SES.

    Args:
        recipient: Recipient email address.
        subject: Email subject.
        body: Email body (plain text).
        from_address: Sender email address.
        region: AWS region for SES.
        configuration_set: SES configuration set name (empty string to skip).

    Raises:
        ClientError: On SES API errors.
    """
    ses_client = _boto3.client("ses", region_name=region)

    send_kwargs: dict[str, Any] = {
        "Source": from_address,
        "Destination": {"ToAddresses": [recipient]},
        "Message": {
            "Subject": {"Data": subject, "Charset": "UTF-8"},
            "Body": {"Text": {"Data": body, "Charset": "UTF-8"}},
        },
    }
    if configuration_set:
        send_kwargs["ConfigurationSetName"] = configuration_set

    ses_client.send_email(**send_kwargs)
