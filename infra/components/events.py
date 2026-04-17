"""EventBridge custom event bus construct."""

from typing import Any

from aws_cdk import aws_events as events
from constructs import Construct


class EventBus(Construct):
    """Custom EventBridge bus for App domain events.

    Creates an EventBridge event bus that serves as the central hub
    for all domain events published by the API and consumed by listeners.

    Attributes:
        event_bus: The EventBridge event bus.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment: str,
        **kwargs: Any,
    ) -> None:
        """Initialize EventBus construct.

        Args:
            scope: CDK scope.
            construct_id: Unique identifier.
            environment: Deployment environment name.
            **kwargs: Additional construct properties.
        """
        super().__init__(scope, construct_id, **kwargs)

        self.event_bus = events.EventBus(
            self,
            "EventBus",
            event_bus_name=f"app-{environment}-event-bus",
        )
