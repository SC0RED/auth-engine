"""Event-to-listener routing configuration.

This module defines which EventBridge events are routed to which listener
Lambdas. These mappings are used by:
1. CDK (Session 0) to configure EventBridge rules
2. Integration tests to verify event handling coverage

Routing Strategy:
- **Audit Listener**: Subscribes to ALL events for complete audit trail
- **Email Listener**: Subscribes to events that trigger user-facing emails
- **Session Revocation Listener**: Subscribes to events that require token revocation

Each listener Lambda has its own EventBridge rule with an event pattern that
matches the events listed in its subscription list.
"""

from __future__ import annotations

from src.user_management.events import catalog

# =============================================================================
# Audit Listener - Subscribes to ALL Events
# =============================================================================

AUDIT_LISTENER_EVENTS = [
    # Tenant Events (6)
    catalog.TENANT_CREATED,
    catalog.TENANT_ONBOARDED,
    catalog.TENANT_UPDATED,
    catalog.TENANT_SUSPENDED,
    catalog.TENANT_CHURNED,
    catalog.TENANT_REACTIVATED,
    # User Events (6)
    catalog.USER_CREATED,
    catalog.USER_INVITED,
    catalog.USER_DEACTIVATED,
    catalog.USER_UPDATED,
    catalog.USER_ROLE_ASSIGNED,
    catalog.USER_FACILITY_UPDATED,
    # Role Events (3)
    catalog.ROLE_CREATED,
    catalog.ROLE_UPDATED,
    catalog.ROLE_DEACTIVATED,
    # Facility Events (3)
    catalog.FACILITY_CREATED,
    catalog.FACILITY_UPDATED,
    catalog.FACILITY_DEACTIVATED,
    # Auth Events (5)
    catalog.LOGIN_SUCCESS,
    catalog.LOGIN_FAILED,
    catalog.USER_LOGOUT,
    catalog.PASSWORD_CHANGED,
    catalog.PASSWORD_RESET_REQUESTED,
]  # Total: 23 events

# =============================================================================
# Email Listener - Subscribes to Events that Trigger Emails
# =============================================================================

EMAIL_LISTENER_EVENTS = [
    # Welcome email after onboarding completes
    catalog.TENANT_ONBOARDED,
    # Invitation email with signup link
    catalog.USER_INVITED,
    # Password reset email with reset link
    catalog.PASSWORD_RESET_REQUESTED,
    # Deactivation notice
    catalog.USER_DEACTIVATED,
    # Organization suspension notice
    catalog.TENANT_SUSPENDED,
    # Organization churn notice
    catalog.TENANT_CHURNED,
    # Password change confirmation
    catalog.PASSWORD_CHANGED,
]  # Total: 7 events

# =============================================================================
# Session Revocation Listener - Subscribes to Events Requiring Token Revocation
# =============================================================================

SESSION_REVOCATION_LISTENER_EVENTS = [
    # Revoke individual user's tokens
    catalog.USER_DEACTIVATED,
    # Revoke all users' tokens in organization
    catalog.TENANT_SUSPENDED,
    # Revoke all users' tokens in organization
    catalog.TENANT_CHURNED,
    # Explicit logout revocation
    catalog.USER_LOGOUT,
]  # Total: 4 events

# =============================================================================
# Validation
# =============================================================================


def validate_routing_coverage() -> None:
    """Verify every event is handled by at least the audit listener.

    Raises:
        ValueError: If event count doesn't match catalog or if events are missing.
    """
    # Verify audit listener has all events
    all_catalog_events = set(catalog.ALL_EVENTS)
    all_audit_events = set(AUDIT_LISTENER_EVENTS)

    if all_audit_events != all_catalog_events:
        missing = all_catalog_events - all_audit_events
        extra = all_audit_events - all_catalog_events
        error_parts: list[str] = []

        if missing:
            error_parts.append(f"Missing from audit listener: {missing}")
        if extra:
            error_parts.append(f"Extra in audit listener: {extra}")

        message = " | ".join(error_parts)
        raise ValueError(message)

    # Verify no duplicates within each listener
    for listener_name, events in [
        ("AUDIT_LISTENER_EVENTS", AUDIT_LISTENER_EVENTS),
        ("EMAIL_LISTENER_EVENTS", EMAIL_LISTENER_EVENTS),
        ("SESSION_REVOCATION_LISTENER_EVENTS", SESSION_REVOCATION_LISTENER_EVENTS),
    ]:
        if len(events) != len(set(events)):
            duplicates = {event for event in events if events.count(event) > 1}
            message = f"Duplicate events in {listener_name}: {duplicates}"
            raise ValueError(message)

    # Verify email and revocation events are subset of audit events
    email_events = set(EMAIL_LISTENER_EVENTS)
    revocation_events = set(SESSION_REVOCATION_LISTENER_EVENTS)

    if not email_events.issubset(all_audit_events):
        invalid = email_events - all_audit_events
        message = f"Email listener has invalid events not in catalog: {invalid}"
        raise ValueError(message)

    if not revocation_events.issubset(all_audit_events):
        invalid = revocation_events - all_audit_events
        message = f"Session revocation listener has invalid events not in catalog: {invalid}"
        raise ValueError(message)


# =============================================================================
# Event Pattern Generation for CDK
# =============================================================================


def get_event_pattern(listener_events: list[str]) -> dict[str, list[str]]:
    """Generate EventBridge event pattern for a listener's subscriptions.

    Args:
        listener_events: List of event names the listener subscribes to.

    Returns:
        EventBridge event pattern dictionary for CDK.

    Example:
        >>> get_event_pattern(EMAIL_LISTENER_EVENTS)
        {
            "source": ["app.user-management"],
            "detail-type": [
                "TenantOnboarded",
                "UserInvited",
                "PasswordResetRequested",
                ...
            ]
        }
    """
    return {
        "source": ["app.user-management"],
        "detail-type": listener_events,
    }


# =============================================================================
# Summary
# =============================================================================

# For documentation and verification
ROUTING_SUMMARY = {
    "total_events": len(catalog.ALL_EVENTS),
    "audit_listener": {
        "subscribes_to": len(AUDIT_LISTENER_EVENTS),
        "coverage": "100% (all events)",
    },
    "email_listener": {
        "subscribes_to": len(EMAIL_LISTENER_EVENTS),
        "coverage": f"{len(EMAIL_LISTENER_EVENTS) / len(catalog.ALL_EVENTS) * 100:.1f}%",
    },
    "session_revocation_listener": {
        "subscribes_to": len(SESSION_REVOCATION_LISTENER_EVENTS),
        "coverage": (
            f"{len(SESSION_REVOCATION_LISTENER_EVENTS) / len(catalog.ALL_EVENTS) * 100:.1f}%"
        ),
    },
}


# Run validation on import to catch configuration errors early
validate_routing_coverage()
