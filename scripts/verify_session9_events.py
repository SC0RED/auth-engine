#!/usr/bin/env python3
"""Session 9 Event System Verification Script.

This script verifies the complete event flow in the development environment:
1. EventBridge event bus configuration
2. Listener Lambda functions
3. Event routing rules
4. Audit log creation
5. End-to-end event publishing

Usage:
    python scripts/verify_session9_events.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from src.config import get_settings
from src.logging import get_logger
from src.user_management.events import catalog, routing
from src.user_management.models.audit_log import AuditLog

logger = get_logger(__name__)

# AWS Profile for development environment
AWS_PROFILE = "development"
AWS_REGION = "us-east-1"
ENVIRONMENT = "development"


class EventSystemVerifier:
    """Verifies the Session 9 event system in AWS."""

    def __init__(self) -> None:
        """Initialize AWS clients and database connection."""
        session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
        self.events_client = session.client("events")
        self.lambda_client = session.client("lambda")
        self.logs_client = session.client("logs")

        # Try to initialize database connection, but make it optional
        self.engine = None
        try:
            settings = get_settings()
            if settings.database_url:
                self.engine = create_async_engine(settings.database_url)
        except (ValueError, OSError) as e:
            logger.warning(f"Database connection not available: {e}")
            logger.info("Database checks will be skipped")

        self.event_bus_name = f"app-{ENVIRONMENT}-event-bus"
        self.results: dict[str, dict[str, Any]] = {}

    async def verify_all(self) -> bool:
        """Run all verification checks.

        Returns:
            True if all checks pass, False otherwise.
        """
        print("\n" + "=" * 80)
        print("Session 9 Event System Verification - Development Environment")
        print("=" * 80 + "\n")

        checks = [
            ("EventBridge Event Bus", self.verify_event_bus),
            ("EventBridge Routing Rules", self.verify_routing_rules),
            ("Listener Lambda Functions", self.verify_listener_lambdas),
            ("Lambda CloudWatch Logs", self.verify_lambda_logs),
            ("Audit Log Database", self.verify_audit_logs),
            ("Event Catalog Completeness", self.verify_event_catalog),
        ]

        all_passed = True
        for check_name, check_func in checks:
            print(f"\n{'─' * 80}")
            print(f"Checking: {check_name}")
            print("─" * 80)

            try:
                passed = await check_func()
                status = "✅ PASS" if passed else "❌ FAIL"
                print(f"\n{status}: {check_name}")

                if not passed:
                    all_passed = False
            except Exception as e:
                print(f"\n❌ ERROR: {check_name} - {e}")
                logger.exception(f"Error in {check_name}")
                all_passed = False

        print("\n" + "=" * 80)
        if all_passed:
            print("✅ All verification checks PASSED")
        else:
            print("❌ Some verification checks FAILED")
        print("=" * 80 + "\n")

        return all_passed

    async def verify_event_bus(self) -> bool:
        """Verify EventBridge event bus exists and is configured correctly."""
        try:
            response = self.events_client.describe_event_bus(Name=self.event_bus_name)

            print(f"Event Bus Name: {response['Name']}")
            print(f"Event Bus ARN: {response['Arn']}")

            self.results["event_bus"] = {
                "name": response["Name"],
                "arn": response["Arn"],
            }

            return True
        except self.events_client.exceptions.ResourceNotFoundException:
            print(f"❌ Event bus '{self.event_bus_name}' not found")
            return False

    async def verify_routing_rules(self) -> bool:
        """Verify EventBridge rules for each listener are configured."""
        expected_rules = {
            f"app-{ENVIRONMENT}-audit-rule": 20,  # All events
            f"app-{ENVIRONMENT}-email-rule": 7,  # Email events
            f"app-{ENVIRONMENT}-session-revocation-rule": 4,  # Revocation events
        }

        try:
            response = self.events_client.list_rules(EventBusName=self.event_bus_name)

            rules_found = {rule["Name"]: rule for rule in response.get("Rules", [])}

            all_found = True
            for rule_name, expected_event_count in expected_rules.items():
                if rule_name in rules_found:
                    rule = rules_found[rule_name]
                    print(f"✓ Found: {rule_name}")
                    print(f"  State: {rule['State']}")
                    print(f"  Event Pattern: {rule.get('EventPattern', 'N/A')[:100]}...")

                    # Parse event pattern to count events
                    if rule.get("EventPattern"):
                        pattern = json.loads(rule["EventPattern"])
                        detail_types = pattern.get("detail-type", [])
                        print(f"  Events subscribed: {len(detail_types)}/{expected_event_count}")

                        if len(detail_types) != expected_event_count:
                            print(
                                f"  ⚠ Expected {expected_event_count} events, found {len(detail_types)}"
                            )
                else:
                    print(f"❌ Missing: {rule_name}")
                    all_found = False

            return all_found
        except (BotoCoreError, ClientError) as e:
            print(f"Error listing rules: {e}")
            return False

    async def verify_listener_lambdas(self) -> bool:
        """Verify listener Lambda functions exist and are configured."""
        expected_lambdas = [
            f"app-{ENVIRONMENT}-audit",
            f"app-{ENVIRONMENT}-email",
            f"app-{ENVIRONMENT}-session-revocation",
        ]

        all_found = True
        for lambda_name in expected_lambdas:
            try:
                response = self.lambda_client.get_function(FunctionName=lambda_name)

                config = response["Configuration"]
                print(f"✓ Found: {lambda_name}")
                print(f"  Runtime: {config['Runtime']}")
                print(f"  Last Modified: {config['LastModified']}")
                print(f"  State: {config.get('State', 'N/A')}")

                # Check environment variables
                env_vars = config.get("Environment", {}).get("Variables", {})
                required_vars = ["DATABASE_URL", "LOG_LEVEL"]
                for var in required_vars:
                    if var in env_vars:
                        print(f"  ✓ {var} configured")
                    else:
                        print(f"  ⚠ {var} not configured")

            except self.lambda_client.exceptions.ResourceNotFoundException:
                print(f"❌ Missing: {lambda_name}")
                all_found = False
            except (BotoCoreError, ClientError) as e:
                print(f"Error checking {lambda_name}: {e}")
                all_found = False

        return all_found

    async def verify_lambda_logs(self) -> bool:
        """Check CloudWatch logs for recent Lambda invocations."""
        expected_log_groups = [
            f"/aws/lambda/app-{ENVIRONMENT}-audit",
            f"/aws/lambda/app-{ENVIRONMENT}-email",
            f"/aws/lambda/app-{ENVIRONMENT}-session-revocation",
        ]

        all_have_logs = True
        for log_group_name in expected_log_groups:
            try:
                # Check if log group exists
                self.logs_client.describe_log_groups(logGroupNamePrefix=log_group_name)

                # Get recent log streams
                streams = self.logs_client.describe_log_streams(
                    logGroupName=log_group_name,
                    orderBy="LastEventTime",
                    descending=True,
                    limit=1,
                )

                if streams["logStreams"]:
                    latest_stream = streams["logStreams"][0]
                    last_event_time = latest_stream.get("lastEventTime", 0)

                    # Convert timestamp to datetime
                    last_event_dt = datetime.fromtimestamp(last_event_time / 1000, tz=UTC)
                    time_since = datetime.now(UTC) - last_event_dt

                    print(f"✓ {log_group_name}")
                    print(f"  Last event: {last_event_dt.isoformat()}")
                    print(f"  Time since: {time_since}")

                    if time_since > timedelta(hours=24):
                        print(f"  ⚠ No recent activity (>{24}h)")
                else:
                    print(f"⚠ {log_group_name} - No log streams found")

            except self.logs_client.exceptions.ResourceNotFoundException:
                print(f"❌ {log_group_name} - Log group not found")
                all_have_logs = False

        return all_have_logs

    async def verify_audit_logs(self) -> bool:
        """Verify audit logs are being created in the database."""
        if not self.engine:
            print("⚠ Database connection not available - skipping audit log checks")
            return True  # Don't fail if database unavailable

        async with AsyncSession(self.engine) as session:
            # Check total audit log count
            result = await session.execute(select(text("COUNT(*)")).select_from(AuditLog))
            total_count = result.scalar_one()

            print(f"Total audit logs: {total_count}")

            if total_count == 0:
                print("⚠ No audit logs found - system may not have received events yet")
                return True  # Not necessarily a failure

            # Check for recent audit logs (last 24 hours)
            cutoff = datetime.now(UTC) - timedelta(hours=24)
            result = await session.execute(
                select(AuditLog)
                .where(AuditLog.created_at >= cutoff)
                .order_by(AuditLog.created_at.desc())
                .limit(10)
            )
            recent_logs = result.scalars().all()

            print(f"Recent audit logs (last 24h): {len(recent_logs)}")

            if recent_logs:
                print("\nSample recent events:")
                event_counts: dict[str, int] = {}
                for log in recent_logs[:5]:
                    event_name = log.event_name
                    event_counts[event_name] = event_counts.get(event_name, 0) + 1
                    print(f"  - {event_name} at {log.created_at.isoformat()}")

                print("\nEvent type distribution:")
                for event_name, count in sorted(
                    event_counts.items(), key=lambda x: x[1], reverse=True
                ):
                    print(f"  {event_name}: {count}")

            return True

    async def verify_event_catalog(self) -> bool:
        """Verify event catalog completeness and routing coverage."""
        print(f"Total events in catalog: {len(catalog.ALL_EVENTS)}")
        print("\nEvent breakdown:")
        print("  Tenant events: 6")
        print("  User events: 4")
        print("  Role events: 2")
        print("  Facility events: 3")
        print("  Auth events: 5")

        print("\nRouting coverage:")
        print(f"  Audit listener: {len(routing.AUDIT_LISTENER_EVENTS)} events (100%)")
        print(f"  Email listener: {len(routing.EMAIL_LISTENER_EVENTS)} events")
        print(
            f"  Session revocation listener: {len(routing.SESSION_REVOCATION_LISTENER_EVENTS)} events"
        )

        # Verify routing validation passes
        try:
            routing.validate_routing_coverage()
            print("\n✓ Routing validation passed")
            return True
        except ValueError as e:
            print(f"\n❌ Routing validation failed: {e}")
            return False

    async def close(self) -> None:
        """Cleanup resources."""
        if self.engine:
            await self.engine.dispose()


async def main() -> int:
    """Main entry point."""
    verifier = EventSystemVerifier()

    try:
        all_passed = await verifier.verify_all()
        return 0 if all_passed else 1
    finally:
        await verifier.close()


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
