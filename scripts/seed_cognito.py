"""Cognito user creation helpers for the seed script.

Creates Cognito users with permanent passwords so seeded database users
can authenticate via API Gateway. User details (org, role, facilities)
are looked up from the database at request time — no custom attributes
are stored in Cognito.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

import boto3
from sqlalchemy import select

from src.user_management.models import User

DEFAULT_TEST_PASSWORD = os.getenv(  # gitleaks:allow
    "SEED_TEST_PASSWORD",
    "App123!",
)


def create_cognito_user(
    cognito_client: Any,
    user_pool_id: str,
    username: str,
    email: str,
    password: str,
) -> str:
    """Create a Cognito user with a permanent password.

    Returns the Cognito sub (unique user ID).
    Handles UsernameExistsException by fetching the existing sub.
    """
    try:
        response = cognito_client.admin_create_user(
            UserPoolId=user_pool_id,
            Username=username,
            UserAttributes=[
                {"Name": "email", "Value": email},
                {"Name": "email_verified", "Value": "true"},
            ],
            TemporaryPassword=password,  # gitleaks:allow
            MessageAction="SUPPRESS",
        )
        print(f"  + Created Cognito user: {username}")
        cognito_sub = _extract_sub_from_attributes(
            response["User"]["Attributes"],
        )
    except cognito_client.exceptions.UsernameExistsException:
        print(f"  Already exists in Cognito: {username}")
        response = cognito_client.admin_get_user(
            UserPoolId=user_pool_id,
            Username=username,
        )
        cognito_sub = _extract_sub_from_attributes(
            response["UserAttributes"],
        )

    # Set permanent password (skip forced change flow)
    cognito_client.admin_set_user_password(
        UserPoolId=user_pool_id,
        Username=username,
        Password=password,  # gitleaks:allow
        Permanent=True,
    )

    return cognito_sub


def _extract_sub_from_attributes(
    attributes: list[dict[str, str]],
) -> str:
    """Extract the 'sub' value from a Cognito attributes list."""
    for attribute in attributes:
        if attribute["Name"] == "sub":
            return attribute["Value"]
    message = "Cognito user has no 'sub' attribute"
    raise ValueError(message)


async def seed_cognito_users(
    session: Any,
    user_pool_id: str,
) -> None:
    """Create Cognito users for all seeded DB users and update cognito_sub."""
    print("\nSeeding Cognito users...")

    cognito_client = boto3.client("cognito-idp")

    # Fetch all seeded users from the database
    result = await session.execute(select(User))
    users = result.scalars().all()

    for user in users:
        cognito_sub = await asyncio.to_thread(
            create_cognito_user,
            cognito_client,
            user_pool_id,
            user.email,
            user.email,
            DEFAULT_TEST_PASSWORD,
        )

        # Update the DB user with the real Cognito sub
        user.cognito_sub = cognito_sub
        print(f"    Updated DB cognito_sub for {user.username}: {cognito_sub}")

    await session.flush()
