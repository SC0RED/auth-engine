"""E2E test fixtures for testing against real AWS API Gateway.

Provides:
- AWS credential validation (skip all tests if unavailable)
- Auto-discovery of dev resources from AWS (Secrets Manager, Cognito, CloudFormation)
- Real Aurora PostgreSQL connection via Secrets Manager credentials
- SAVEPOINT-based per-test session for direct DB tests (test_database.py)
- Real Cognito users with permanent passwords and ID tokens
- Committed DB test data (factories) visible to Lambda via real connections
- Async HTTP client pointed at real API Gateway URL
- Explicit teardown of all committed test data

Resources are auto-discovered from the AWS Development account using the
local AWS CLI profile. CDK naming convention: app-development-*.
No manual E2E_* environment variables needed.
"""

import asyncio
import contextlib
import json
import os
import time
import uuid
from collections.abc import AsyncGenerator, Callable, Generator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import boto3
import httpx
import pytest
from alembic import command
from alembic.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from src.config import get_settings
from src.user_management.models.facility import Facility
from src.user_management.models.organization import Organization
from src.user_management.models.organization_type import OrganizationType
from src.user_management.models.role import Role
from src.user_management.models.role_permission import RolePermission
from src.user_management.models.screen import Screen
from src.user_management.models.user import User
from tests.factories.base import set_factory_session
from tests.factories.facility import FacilityFactory
from tests.factories.organization import OrganizationFactory, OrganizationTypeFactory
from tests.factories.role import RoleFactory, RolePermissionFactory, ScreenFactory
from tests.factories.user import UserFactory

os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# CDK resource naming convention for the development environment
_E2E_ENVIRONMENT = "development"
_SECRET_NAME = f"app-{_E2E_ENVIRONMENT}-db-credentials"
_COGNITO_POOL_NAME = f"app-{_E2E_ENVIRONMENT}"
_COGNITO_CLIENT_NAME = f"app-{_E2E_ENVIRONMENT}-client"
_EVENTBRIDGE_BUS_NAME = f"app-{_E2E_ENVIRONMENT}-event-bus"
_CF_STACK_NAME = f"App-{_E2E_ENVIRONMENT}"
_CF_EXPORT_NAME = f"App-{_E2E_ENVIRONMENT}-ApiEndpoint"
_COGNITO_TEST_PASSWORD = "E2eTest!Perm@nent99"

# Screen codes used by permission checks in routes
_INTERNAL_SCREEN_CODES = [
    "internal_organizations",
    "internal_users",
    "internal_roles",
]
_TENANT_SCREEN_CODES = [
    "tenant_users",
    "tenant_roles",
    "tenant_facilities",
    "tenant_organization_profile",
]

# ---------------------------------------------------------------------------
# AWS resource auto-discovery helpers
# ---------------------------------------------------------------------------


def _discover_database_secret_arn(region: str) -> str:
    """Find the database secret ARN by name from Secrets Manager."""
    client: Any = boto3.client("secretsmanager", region_name=region)
    response: dict[str, Any] = client.describe_secret(SecretId=_SECRET_NAME)
    return response["ARN"]


def _discover_cognito_user_pool_id(region: str) -> str:
    """Find the Cognito User Pool ID by name."""
    client: Any = boto3.client("cognito-idp", region_name=region)
    paginator = client.get_paginator("list_user_pools")
    for page in paginator.paginate(MaxResults=60):
        for pool in page["UserPools"]:
            if pool["Name"] == _COGNITO_POOL_NAME:
                return pool["Id"]
    message = f"Cognito User Pool '{_COGNITO_POOL_NAME}' not found"
    raise LookupError(message)


def _discover_cognito_app_client_id(region: str, user_pool_id: str) -> str:
    """Find the Cognito App Client ID by name within the pool."""
    client: Any = boto3.client("cognito-idp", region_name=region)
    paginator = client.get_paginator("list_user_pool_clients")
    for page in paginator.paginate(UserPoolId=user_pool_id, MaxResults=60):
        for app_client in page["UserPoolClients"]:
            if app_client["ClientName"] == _COGNITO_CLIENT_NAME:
                return app_client["ClientId"]
    message = f"Cognito App Client '{_COGNITO_CLIENT_NAME}' not found"
    raise LookupError(message)


def _discover_api_gateway_url(region: str) -> str:
    """Find the API Gateway URL from CloudFormation stack outputs."""
    client: Any = boto3.client("cloudformation", region_name=region)
    response = client.describe_stacks(StackName=_CF_STACK_NAME)
    for stack in response["Stacks"]:
        for output in stack.get("Outputs", []):
            export = output.get("ExportName", "")
            if export == _CF_EXPORT_NAME:
                return output["OutputValue"].rstrip("/")
    message = f"CloudFormation export '{_CF_EXPORT_NAME}' not found"
    raise LookupError(message)


# ---------------------------------------------------------------------------
# 2a. Skip all tests if AWS credentials unavailable
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session", autouse=True)
def verify_aws_credentials() -> None:
    """Skip the entire E2E suite if AWS credentials are not configured."""
    try:
        boto3.client("sts").get_caller_identity()
    except (BotoCoreError, ClientError):
        pytest.skip("AWS credentials not configured — skipping E2E tests")


# ---------------------------------------------------------------------------
# 2b. Auto-discover real AWS resources from Development account
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def e2e_aws_region() -> str:
    """AWS region for E2E tests."""
    return os.environ.get("AWS_DEFAULT_REGION", "us-east-1")


@pytest.fixture(scope="session")
def e2e_database_secret_arn(e2e_aws_region: str) -> str:
    """Auto-discover the database secret ARN from Secrets Manager."""
    override = os.environ.get("E2E_DATABASE_SECRET_ARN", "")
    if override:
        return override
    try:
        return _discover_database_secret_arn(e2e_aws_region)
    except (BotoCoreError, ClientError) as error:
        pytest.skip(f"Cannot discover database secret: {error}")
        return ""


@pytest.fixture(scope="session")
def e2e_cognito_user_pool_id(e2e_aws_region: str) -> str:
    """Auto-discover the Cognito User Pool ID."""
    override = os.environ.get("E2E_COGNITO_USER_POOL_ID", "")
    if override:
        return override
    try:
        return _discover_cognito_user_pool_id(e2e_aws_region)
    except (BotoCoreError, ClientError, LookupError) as error:
        pytest.skip(f"Cannot discover Cognito User Pool: {error}")
        return ""


@pytest.fixture(scope="session")
def e2e_cognito_app_client_id(
    e2e_aws_region: str,
    e2e_cognito_user_pool_id: str,
) -> str:
    """Auto-discover the Cognito App Client ID."""
    override = os.environ.get("E2E_COGNITO_APP_CLIENT_ID", "")
    if override:
        return override
    try:
        return _discover_cognito_app_client_id(e2e_aws_region, e2e_cognito_user_pool_id)
    except (BotoCoreError, ClientError, LookupError) as error:
        pytest.skip(f"Cannot discover Cognito App Client: {error}")
        return ""


@pytest.fixture(scope="session")
def e2e_eventbridge_bus_name() -> str:
    """EventBridge bus name (CDK convention or env var override)."""
    return os.environ.get("E2E_EVENTBRIDGE_BUS_NAME", _EVENTBRIDGE_BUS_NAME)


@pytest.fixture(scope="session")
def e2e_api_gateway_url(e2e_aws_region: str) -> str:
    """Auto-discover the API Gateway URL from CloudFormation outputs."""
    override = os.environ.get("E2E_API_GATEWAY_URL", "")
    if override:
        return override.rstrip("/")
    try:
        return _discover_api_gateway_url(e2e_aws_region)
    except (BotoCoreError, ClientError, LookupError) as error:
        pytest.skip(f"Cannot discover API Gateway URL: {error}")
        return ""


@pytest.fixture(scope="session", autouse=True)
def e2e_configure_app_settings(
    e2e_cognito_user_pool_id: str,
    e2e_cognito_app_client_id: str,
    e2e_eventbridge_bus_name: str,
) -> Generator:
    """Set application env vars so get_settings() picks up real AWS resources."""
    originals = {
        "COGNITO_USER_POOL_ID": os.environ.get("COGNITO_USER_POOL_ID", ""),
        "COGNITO_APP_CLIENT_ID": os.environ.get("COGNITO_APP_CLIENT_ID", ""),
        "EVENTBRIDGE_BUS_NAME": os.environ.get("EVENTBRIDGE_BUS_NAME", ""),
    }
    os.environ["COGNITO_USER_POOL_ID"] = e2e_cognito_user_pool_id
    os.environ["COGNITO_APP_CLIENT_ID"] = e2e_cognito_app_client_id
    os.environ["EVENTBRIDGE_BUS_NAME"] = e2e_eventbridge_bus_name
    get_settings.cache_clear()

    yield

    for key, original in originals.items():
        if original:
            os.environ[key] = original
        else:
            os.environ.pop(key, None)
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 2c. Database connection (session-scoped)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def e2e_database_url(e2e_database_secret_arn: str, e2e_aws_region: str) -> str:
    """Build the async database URL from Secrets Manager credentials."""
    client: Any = boto3.client("secretsmanager", region_name=e2e_aws_region)
    response: dict[str, str] = client.get_secret_value(SecretId=e2e_database_secret_arn)
    credentials: dict[str, str] = json.loads(response["SecretString"])
    username = credentials["username"]
    password = credentials["password"]
    host = credentials.get("host", "localhost")
    port = credentials.get("port", "5432")
    database = credentials.get("dbname", "app")
    return f"postgresql+asyncpg://{username}:{password}@{host}:{port}/{database}"


@pytest.fixture(scope="session")
def e2e_database_engine(e2e_database_url: str) -> Generator:
    """Create async engine connected to real Aurora and run migrations."""
    original_url = os.environ.get("DATABASE_URL", "")
    os.environ["DATABASE_URL"] = e2e_database_url
    get_settings.cache_clear()

    alembic_cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    command.upgrade(alembic_cfg, "head")

    engine = create_async_engine(e2e_database_url)

    yield engine

    loop = asyncio.new_event_loop()
    loop.run_until_complete(engine.dispose())
    loop.close()

    if original_url:
        os.environ["DATABASE_URL"] = original_url
    else:
        os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 2d. Per-test session isolation (SAVEPOINT rollback) for direct DB tests
# ---------------------------------------------------------------------------


@pytest.fixture()
async def e2e_test_session(e2e_database_engine) -> AsyncGenerator[AsyncSession, None]:
    """Per-test session with SAVEPOINT rollback for isolation.

    Used by test_database.py for direct DB tests. Not used by API Gateway tests.
    """
    connection = await e2e_database_engine.connect()
    transaction = await connection.begin()
    nested = await connection.begin_nested()

    session = AsyncSession(bind=connection, expire_on_commit=False)

    set_factory_session(session.sync_session)

    yield session

    await session.close()
    if nested.is_active:
        await nested.rollback()
    await transaction.rollback()
    await connection.close()


# ---------------------------------------------------------------------------
# 2e. Cognito test user management
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def cognito_client(e2e_aws_region: str):
    """Session-scoped boto3 Cognito client."""
    return boto3.client("cognito-idp", region_name=e2e_aws_region)


@pytest.fixture()
def create_cognito_test_user(
    cognito_client,
    e2e_cognito_user_pool_id: str,
):
    """Return a callable that creates a real Cognito user with e2e- prefix.

    Created users are tracked and cleaned up at teardown.
    Used by test_cognito.py for direct Cognito service tests.
    """
    created_usernames: list[str] = []

    default_temporary_credential = "E2eTest!Pass123"

    def _create(
        email: str | None = None,
    ) -> tuple[str, str]:
        resolved_email = email or f"e2e-{uuid.uuid4()}@{_E2E_ENVIRONMENT}.app.io"
        username = resolved_email

        cognito_client.admin_create_user(
            UserPoolId=e2e_cognito_user_pool_id,
            Username=username,
            UserAttributes=[
                {"Name": "email", "Value": resolved_email},
                {"Name": "email_verified", "Value": "true"},
            ],
            TemporaryPassword=default_temporary_credential,
            MessageAction="SUPPRESS",
        )
        created_usernames.append(username)
        return username, resolved_email

    yield _create

    for username in created_usernames:
        with contextlib.suppress(BotoCoreError, ClientError):
            cognito_client.admin_delete_user(
                UserPoolId=e2e_cognito_user_pool_id,
                Username=username,
            )


@pytest.fixture(scope="session", autouse=True)
def cleanup_stale_cognito_test_users(
    cognito_client,
    e2e_cognito_user_pool_id: str,
    verify_aws_credentials,
):
    """Session-scoped finalizer that cleans up any leftover e2e-* users."""
    yield

    with contextlib.suppress(BotoCoreError, ClientError):
        paginator = cognito_client.get_paginator("list_users")
        for page in paginator.paginate(
            UserPoolId=e2e_cognito_user_pool_id,
            Filter='email ^= "e2e-"',
        ):
            for user in page.get("Users", []):
                with contextlib.suppress(BotoCoreError, ClientError):
                    cognito_client.admin_delete_user(
                        UserPoolId=e2e_cognito_user_pool_id,
                        Username=user["Username"],
                    )


# ---------------------------------------------------------------------------
# 2f. Real Cognito test users (session-scoped, 5 users)
# ---------------------------------------------------------------------------


def _extract_cognito_sub(user_response: dict) -> str:
    """Extract the 'sub' attribute from a Cognito admin_create_user response."""
    for attribute in user_response["User"]["Attributes"]:
        if attribute["Name"] == "sub":
            return attribute["Value"]
    message = "Cognito user response missing 'sub' attribute"
    raise LookupError(message)


@dataclass
class CognitoTestUser:
    """A Cognito test user with credentials and sub."""

    email: str
    password: str
    cognito_sub: str


@pytest.fixture(scope="session")
def e2e_cognito_test_users(
    cognito_client,
    e2e_cognito_user_pool_id: str,
) -> Generator[dict[str, CognitoTestUser], None, None]:
    """Create 5 Cognito users with permanent passwords for E2E tests.

    Returns a dict keyed by role name with CognitoTestUser values.
    Teardown deletes all created users.
    """
    run_id = uuid.uuid4().hex[:8]
    role_names = [
        "sysadmin",
        "org_a_admin",
        "org_a_viewer",
        "org_b_admin",
        "org_b_viewer",
    ]

    users: dict[str, CognitoTestUser] = {}
    created_usernames: list[str] = []

    for role_name in role_names:
        email = f"e2e-{role_name}-{run_id}@{_E2E_ENVIRONMENT}.app.io"

        response = cognito_client.admin_create_user(
            UserPoolId=e2e_cognito_user_pool_id,
            Username=email,
            UserAttributes=[
                {"Name": "email", "Value": email},
                {"Name": "email_verified", "Value": "true"},
            ],
            TemporaryPassword="E2eTemp!Init999",
            MessageAction="SUPPRESS",
        )

        cognito_sub = _extract_cognito_sub(response)
        created_usernames.append(email)

        cognito_client.admin_set_user_password(
            UserPoolId=e2e_cognito_user_pool_id,
            Username=email,
            Password=_COGNITO_TEST_PASSWORD,
            Permanent=True,
        )

        users[role_name] = CognitoTestUser(
            email=email,
            password=_COGNITO_TEST_PASSWORD,
            cognito_sub=cognito_sub,
        )

    yield users

    for username in created_usernames:
        with contextlib.suppress(BotoCoreError, ClientError):
            cognito_client.admin_delete_user(
                UserPoolId=e2e_cognito_user_pool_id,
                Username=username,
            )


# ---------------------------------------------------------------------------
# 2g. Cognito ID tokens (session-scoped)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def e2e_cognito_tokens(
    e2e_api_gateway_url: str,
    e2e_cognito_test_users: dict[str, CognitoTestUser],
) -> dict[str, str]:
    """Authenticate each test user via /auth/login and return ID tokens.

    Uses the real login endpoint so E2E tests exercise the full auth flow
    (API Gateway -> Lambda -> Cognito) rather than calling Cognito directly.
    """
    tokens: dict[str, str] = {}
    with httpx.Client(base_url=e2e_api_gateway_url, timeout=30.0) as client:
        for role_name, user in e2e_cognito_test_users.items():
            response = client.post(
                "/auth/login",
                json={"username": user.email, "password": user.password},
            )
            response.raise_for_status()
            body = response.json()
            data = body.get("data", body)
            tokens[role_name] = data["access_token"]
    return tokens


# ---------------------------------------------------------------------------
# 2h. Committed DB test data (session-scoped)
# ---------------------------------------------------------------------------


@dataclass
class E2EWorld:
    """All test entities created in the database for E2E tests."""

    org_type_id: uuid.UUID
    org_a_id: uuid.UUID
    org_b_id: uuid.UUID
    org_a_name: str
    org_b_name: str
    org_a_admin_role_id: uuid.UUID
    org_a_admin_role_name: str
    org_a_viewer_role_id: uuid.UUID
    org_a_viewer_role_name: str
    org_b_admin_role_id: uuid.UUID
    org_b_admin_role_name: str
    org_b_viewer_role_id: uuid.UUID
    org_b_viewer_role_name: str
    sysadmin_role_id: uuid.UUID
    sysadmin_user_id: uuid.UUID
    org_a_admin_user_id: uuid.UUID
    org_a_viewer_user_id: uuid.UUID
    org_b_admin_user_id: uuid.UUID
    org_b_viewer_user_id: uuid.UUID
    org_a_facility_id: uuid.UUID
    org_a_facility_name: str
    org_b_facility_id: uuid.UUID
    org_b_facility_name: str
    screen_ids: list[uuid.UUID] = field(default_factory=list)
    role_permission_ids: list[uuid.UUID] = field(default_factory=list)


async def _get_or_create_screens(session: AsyncSession) -> list[Screen]:
    """Fetch existing screens or create them if missing."""
    all_codes = _INTERNAL_SCREEN_CODES + _TENANT_SCREEN_CODES
    result = await session.execute(select(Screen).where(Screen.code.in_(all_codes)))
    existing = {s.code: s for s in result.scalars().all()}

    screens = []
    for code in all_codes:
        if code in existing:
            screens.append(existing[code])
        else:
            is_internal = code.startswith("internal_")
            screen = await ScreenFactory.async_create(
                session,
                code=code,
                name=code.replace("_", " ").title(),
                is_internal=is_internal,
            )
            screens.append(screen)
    return screens


async def _create_test_world(
    database_url: str,
    cognito_test_users: dict[str, CognitoTestUser],
) -> E2EWorld:
    """Create all test entities in the DB, committed so Lambda can see them."""
    engine = create_async_engine(database_url)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        # Organization type
        run_suffix = uuid.uuid4().hex[:6]
        org_type = await OrganizationTypeFactory.async_create(
            session,
            code=f"E2E_TYPE_{run_suffix}",
            name=f"E2E Type {run_suffix}",
        )

        # Two organizations
        org_a = await OrganizationFactory.async_create(
            session,
            organization_type_id=org_type.id,
            name=f"E2E Org A {uuid.uuid4().hex[:6]}",
            allow_platform_admin_access=True,
            primary_contact_email=f"e2e-org-a@{_E2E_ENVIRONMENT}.app.io",
        )
        org_b = await OrganizationFactory.async_create(
            session,
            organization_type_id=org_type.id,
            name=f"E2E Org B {uuid.uuid4().hex[:6]}",
            primary_contact_email=f"e2e-org-b@{_E2E_ENVIRONMENT}.app.io",
        )

        # Facilities (one per org)
        org_a_facility = await FacilityFactory.async_create(
            session,
            organization_id=org_a.id,
            name=f"E2E Facility A {uuid.uuid4().hex[:6]}",
        )
        org_b_facility = await FacilityFactory.async_create(
            session,
            organization_id=org_b.id,
            name=f"E2E Facility B {uuid.uuid4().hex[:6]}",
        )

        # Screens (get existing or create)
        screens = await _get_or_create_screens(session)
        screen_ids = [s.id for s in screens]

        # Roles for org A
        org_a_admin_role = await RoleFactory.async_create(
            session,
            organization_id=org_a.id,
            name=f"E2E OrgA Admin {uuid.uuid4().hex[:6]}",
        )
        org_a_viewer_role = await RoleFactory.async_create(
            session,
            organization_id=org_a.id,
            name=f"E2E OrgA Viewer {uuid.uuid4().hex[:6]}",
        )

        # Roles for org B
        org_b_admin_role = await RoleFactory.async_create(
            session,
            organization_id=org_b.id,
            name=f"E2E OrgB Admin {uuid.uuid4().hex[:6]}",
        )
        org_b_viewer_role = await RoleFactory.async_create(
            session,
            organization_id=org_b.id,
            name=f"E2E OrgB Viewer {uuid.uuid4().hex[:6]}",
        )

        # Sysadmin role (internal, no org)
        sysadmin_role = await RoleFactory.async_create(
            session,
            internal_role=True,
            name=f"E2E Sysadmin {uuid.uuid4().hex[:6]}",
        )

        # Role permissions
        role_permission_ids: list[uuid.UUID] = []

        # Admin roles get full_access on all screens
        for admin_role in [org_a_admin_role, org_b_admin_role, sysadmin_role]:
            for screen in screens:
                rp = await RolePermissionFactory.async_create(
                    session,
                    role_id=admin_role.id,
                    screen_id=screen.id,
                    full_access=True,
                )
                role_permission_ids.append(rp.id)

        # Viewer roles get read_only on tenant screens only
        tenant_screens = [s for s in screens if not s.is_internal]
        for viewer_role in [org_a_viewer_role, org_b_viewer_role]:
            for screen in tenant_screens:
                rp = await RolePermissionFactory.async_create(
                    session,
                    role_id=viewer_role.id,
                    screen_id=screen.id,
                    read_only=True,
                )
                role_permission_ids.append(rp.id)

        # Users
        sysadmin = await UserFactory.async_create(
            session,
            internal_user=True,
            email=cognito_test_users["sysadmin"].email,
            username=cognito_test_users["sysadmin"].email,
            cognito_sub=cognito_test_users["sysadmin"].cognito_sub,
            role_id=sysadmin_role.id,
        )

        org_a_admin = await UserFactory.async_create(
            session,
            organization_id=org_a.id,
            role_id=org_a_admin_role.id,
            email=cognito_test_users["org_a_admin"].email,
            username=cognito_test_users["org_a_admin"].email,
            cognito_sub=cognito_test_users["org_a_admin"].cognito_sub,
        )

        org_a_viewer = await UserFactory.async_create(
            session,
            organization_id=org_a.id,
            role_id=org_a_viewer_role.id,
            email=cognito_test_users["org_a_viewer"].email,
            username=cognito_test_users["org_a_viewer"].email,
            cognito_sub=cognito_test_users["org_a_viewer"].cognito_sub,
        )

        org_b_admin = await UserFactory.async_create(
            session,
            organization_id=org_b.id,
            role_id=org_b_admin_role.id,
            email=cognito_test_users["org_b_admin"].email,
            username=cognito_test_users["org_b_admin"].email,
            cognito_sub=cognito_test_users["org_b_admin"].cognito_sub,
        )

        org_b_viewer = await UserFactory.async_create(
            session,
            organization_id=org_b.id,
            role_id=org_b_viewer_role.id,
            email=cognito_test_users["org_b_viewer"].email,
            username=cognito_test_users["org_b_viewer"].email,
            cognito_sub=cognito_test_users["org_b_viewer"].cognito_sub,
        )

        await session.commit()

        world = E2EWorld(
            org_type_id=org_type.id,
            org_a_id=org_a.id,
            org_b_id=org_b.id,
            org_a_name=org_a.name,
            org_b_name=org_b.name,
            org_a_admin_role_id=org_a_admin_role.id,
            org_a_admin_role_name=org_a_admin_role.name,
            org_a_viewer_role_id=org_a_viewer_role.id,
            org_a_viewer_role_name=org_a_viewer_role.name,
            org_b_admin_role_id=org_b_admin_role.id,
            org_b_admin_role_name=org_b_admin_role.name,
            org_b_viewer_role_id=org_b_viewer_role.id,
            org_b_viewer_role_name=org_b_viewer_role.name,
            sysadmin_role_id=sysadmin_role.id,
            sysadmin_user_id=sysadmin.id,
            org_a_admin_user_id=org_a_admin.id,
            org_a_viewer_user_id=org_a_viewer.id,
            org_b_admin_user_id=org_b_admin.id,
            org_b_viewer_user_id=org_b_viewer.id,
            org_a_facility_id=org_a_facility.id,
            org_a_facility_name=org_a_facility.name,
            org_b_facility_id=org_b_facility.id,
            org_b_facility_name=org_b_facility.name,
            screen_ids=screen_ids,
            role_permission_ids=role_permission_ids,
        )

    await engine.dispose()
    return world


async def _teardown_test_world(database_url: str, world: E2EWorld) -> None:
    """Delete all test entities in reverse FK order."""
    engine = create_async_engine(database_url)
    org_ids = [world.org_a_id, world.org_b_id]

    async with AsyncSession(engine) as session:
        # NULL out onboarded_by FK on test orgs before deleting users
        await session.execute(
            text("UPDATE organizations SET onboarded_by = NULL WHERE id = ANY(:ids)"),
            {"ids": org_ids},
        )

        # Users — delete ALL users in test-world orgs (includes test-created users)
        await session.execute(
            delete(User).where(User.organization_id.in_(org_ids)),
        )
        # Also delete the sysadmin user (org_id is NULL for internal users)
        await session.execute(
            delete(User).where(User.id == world.sysadmin_user_id),
        )

        # Role permissions (FK to roles and screens)
        if world.role_permission_ids:
            await session.execute(
                delete(RolePermission).where(
                    RolePermission.id.in_(world.role_permission_ids),
                ),
            )

        # Roles — delete ALL roles in test-world orgs (includes test-created roles)
        await session.execute(
            delete(Role).where(Role.organization_id.in_(org_ids)),
        )
        # Also delete the sysadmin role (org_id is NULL for internal roles)
        await session.execute(
            delete(Role).where(Role.id == world.sysadmin_role_id),
        )

        # Facilities — delete ALL facilities in test-world orgs
        await session.execute(
            delete(Facility).where(Facility.organization_id.in_(org_ids)),
        )

        # Audit log entries referencing test-world orgs
        await session.execute(
            text("DELETE FROM audit_log WHERE organization_id = ANY(:ids)"),
            {"ids": org_ids},
        )

        # Organization relationships referencing test-world orgs
        await session.execute(
            text(
                "DELETE FROM organization_relationships"
                " WHERE organization_id = ANY(:ids) OR related_organization_id = ANY(:ids)"
            ),
            {"ids": org_ids},
        )

        # Organizations (FK to organization_type)
        await session.execute(delete(Organization).where(Organization.id.in_(org_ids)))

        # Organization type
        await session.execute(
            delete(OrganizationType).where(OrganizationType.id == world.org_type_id),
        )

        # Don't delete screens — they may be shared/pre-existing

        await session.commit()

    await engine.dispose()


@pytest.fixture(scope="session")
def e2e_test_world(
    e2e_database_url: str,
    e2e_database_engine,
    e2e_cognito_test_users: dict[str, CognitoTestUser],
) -> Generator[E2EWorld, None, None]:
    """Create committed DB test data visible to Lambda.

    Uses own engines (not e2e_database_engine) to avoid event loop conflicts.
    e2e_database_engine is listed as a dependency to ensure migrations run first.
    """
    loop = asyncio.new_event_loop()
    world = loop.run_until_complete(
        _create_test_world(e2e_database_url, e2e_cognito_test_users),
    )

    yield world

    loop.run_until_complete(_teardown_test_world(e2e_database_url, world))
    loop.close()


# ---------------------------------------------------------------------------
# 2i. HTTP client (real API Gateway)
# ---------------------------------------------------------------------------


@pytest.fixture()
async def e2e_client(
    e2e_api_gateway_url: str,
) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Async HTTP client pointed at the real API Gateway URL."""
    async with httpx.AsyncClient(
        base_url=e2e_api_gateway_url,
        timeout=30.0,
    ) as client:
        yield client


@pytest.fixture()
def e2e_authenticated_client(
    e2e_client: httpx.AsyncClient,
    e2e_cognito_tokens: dict[str, str],
) -> Callable[[str], httpx.AsyncClient]:
    """Return a callable that sets the Authorization header for a given role."""

    def _authenticate(role_name: str) -> httpx.AsyncClient:
        token = e2e_cognito_tokens[role_name]
        e2e_client.headers["Authorization"] = f"Bearer {token}"
        return e2e_client

    return _authenticate


# ---------------------------------------------------------------------------
# 2j. Listener verification fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def poll_until():
    """Return async polling helper for waiting on listener side effects.

    Listeners process events asynchronously (API → EventBridge → Lambda → DB),
    typically taking 2-10 seconds. This helper polls a check function until
    it returns a truthy value or the timeout expires.
    """

    async def _poll(check_fn, *, timeout=30, interval=2):
        deadline = time.monotonic() + timeout
        last_result = None
        while time.monotonic() < deadline:
            last_result = await check_fn()
            if last_result:
                return last_result
            await asyncio.sleep(interval)
        return last_result

    return _poll


@pytest.fixture()
async def e2e_read_session(e2e_database_engine) -> AsyncGenerator[AsyncSession, None]:
    """Read session for verifying listener side effects.

    Unlike e2e_test_session, this does NOT use SAVEPOINT rollback,
    so it can see rows committed by external processes (Lambda listeners).
    """
    async with AsyncSession(e2e_database_engine, expire_on_commit=False) as session:
        yield session


@pytest.fixture(scope="session")
def ses_client(e2e_aws_region: str):
    """Session-scoped SES client for email send verification."""
    return boto3.client("ses", region_name=e2e_aws_region)


@pytest.fixture(scope="session")
def logs_client(e2e_aws_region: str):
    """Session-scoped CloudWatch Logs client."""
    return boto3.client("logs", region_name=e2e_aws_region)


def fetch_recent_lambda_errors(
    logs_client: Any,
    function_name: str,
    *,
    seconds_ago: int = 60,
) -> list[str]:
    """Fetch recent ERROR-level log lines from a Lambda's CloudWatch log group.

    Args:
        logs_client: boto3 CloudWatch Logs client.
        function_name: Lambda function name.
        seconds_ago: How far back to search.

    Returns:
        List of error message strings (empty if none found).
    """
    log_group = f"/aws/lambda/{function_name}"
    start_time = int((time.time() - seconds_ago) * 1000)

    try:
        response = logs_client.filter_log_events(
            logGroupName=log_group,
            startTime=start_time,
            filterPattern="ERROR",
            limit=10,
        )
        return [event["message"].strip() for event in response.get("events", [])]
    except (BotoCoreError, ClientError):
        return []
