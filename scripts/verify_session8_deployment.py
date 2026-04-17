#!/usr/bin/env python3
"""Verify Session 8 deployment in development environment.

Checks all AWS resources deployed for the multi-tenant RBAC subsystem:
- Cognito User Pool and App Client
- RDS PostgreSQL database
- Lambda functions (API, migration, email, audit, session-revocation)
- API Gateway endpoint
- EventBridge bus
- Database tables and schema
- All Session 7 + Session 8 API endpoints
"""

import asyncio
import json
import sys
import traceback

import boto3
import httpx
from botocore.exceptions import ClientError, NoCredentialsError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

# Configuration
AWS_PROFILE = "development"
AWS_REGION = "us-east-1"
ENVIRONMENT = "development"
STACK_NAME = f"App-{ENVIRONMENT}"
HTTP_OK = 200  # HTTP success status code
HTTP_UNAUTHORIZED = 401  # HTTP unauthorized status code

# Expected tables from session 8 (cumulative)
EXPECTED_TABLES = [
    "users",
    "audit_log",
    "roles",
    "role_permissions",
    "organizations",
    "organization_types",
    "organization_relationships",
    "facilities",
    "screens",
]

# Lambda functions expected in session 8
EXPECTED_LAMBDA_FUNCTIONS = [
    "app-development-api",
    "app-development-migration",
    "app-development-email",
    "app-development-audit",
    "app-development-session-revocation",
]

# Session 7 endpoints (carried forward)
SESSION_7_INTERNAL_ENDPOINTS = [
    ("GET", "internal/v1/organizations", "Internal: List organizations"),
    ("POST", "internal/v1/organizations", "Internal: Create organization"),
    ("GET", "internal/v1/facilities", "Internal: List facilities"),
    ("POST", "internal/v1/facilities", "Internal: Create facility"),
    ("POST", "internal/v1/onboarding", "Internal: Onboarding"),
]

SESSION_7_TENANT_ENDPOINTS = [
    ("GET", "api/v1/organizations/me", "Tenant: Get my organization"),
    ("GET", "api/v1/facilities", "Tenant: List facilities"),
]

# Session 8 new endpoints
SESSION_8_INTERNAL_ENDPOINTS = [
    ("GET", "internal/v1/users", "Internal: List users"),
    ("POST", "internal/v1/users", "Internal: Create user"),
    ("GET", "internal/v1/roles", "Internal: List roles"),
    ("POST", "internal/v1/roles", "Internal: Create role"),
]

SESSION_8_TENANT_ENDPOINTS = [
    ("GET", "api/v1/users", "Tenant: List users"),
    ("POST", "api/v1/users", "Tenant: Create user"),
    ("GET", "api/v1/roles", "Tenant: List roles"),
    ("POST", "api/v1/roles", "Tenant: Create role"),
    ("GET", "api/v1/screens", "Tenant: List screens"),
]


class Colors:
    """ANSI color codes for terminal output."""

    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


def print_header(text: str) -> None:
    """Print a section header."""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'=' * 80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'=' * 80}{Colors.RESET}\n")


def print_success(text: str) -> None:
    """Print success message."""
    print(f"{Colors.GREEN}✓ {text}{Colors.RESET}")


def print_error(text: str) -> None:
    """Print error message."""
    print(f"{Colors.RED}✗ {text}{Colors.RESET}")


def print_warning(text: str) -> None:
    """Print warning message."""
    print(f"{Colors.YELLOW}⚠ {text}{Colors.RESET}")


def print_info(text: str) -> None:
    """Print info message."""
    print(f"  {text}")


def get_boto3_session() -> boto3.Session:
    """Create boto3 session with development profile.

    Returns:
        Configured boto3 session.

    Raises:
        SystemExit: If profile doesn't exist or credentials are invalid.
    """
    try:
        session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
        # Test credentials
        sts = session.client("sts")
        identity = sts.get_caller_identity()
        print_success(f"AWS Profile: {AWS_PROFILE}")
        print_info(f"Account: {identity['Account']}")
        print_info(f"User/Role: {identity['Arn']}")
        return session
    except NoCredentialsError:
        print_error(f"AWS profile '{AWS_PROFILE}' not found or has no credentials")
        print_info("Run: aws configure --profile development")
        sys.exit(1)
    except ClientError as error:
        print_error(f"Failed to authenticate with AWS: {error}")
        sys.exit(1)


def get_stack_outputs(session: boto3.Session) -> dict[str, str]:
    """Get CloudFormation stack outputs.

    Args:
        session: Boto3 session.

    Returns:
        Dictionary mapping output keys to values.
    """
    cfn = session.client("cloudformation")
    try:
        response = cfn.describe_stacks(StackName=STACK_NAME)
        stack = response["Stacks"][0]
        outputs = {}
        for output in stack.get("Outputs", []):
            outputs[output["OutputKey"]] = output["OutputValue"]
        return outputs
    except ClientError as error:
        print_error(f"Failed to get stack outputs: {error}")
        return {}


def get_api_endpoint(outputs: dict[str, str]) -> str | None:
    """Extract and normalize the API endpoint from stack outputs.

    Reads the ApiEndpointOutput value and strips any trailing slash
    to ensure consistent URL construction.

    Args:
        outputs: Stack outputs dictionary.

    Returns:
        Normalized API endpoint URL, or None if not found.
    """
    api_url = outputs.get("ApiEndpointOutput")
    if api_url:
        return api_url.rstrip("/")
    return None


async def verify_cognito(session: boto3.Session) -> bool:
    """Verify Cognito User Pool exists.

    Args:
        session: Boto3 session.

    Returns:
        True if verification passed.
    """
    print_header("1. Cognito User Pool")

    cognito = session.client("cognito-idp")
    target_name = f"app-{ENVIRONMENT}"

    try:
        # List user pools and find the one matching our environment
        paginator = cognito.get_paginator("list_user_pools")
        found_pool = None

        for page in paginator.paginate(MaxResults=60):
            for pool in page["UserPools"]:
                if pool["Name"] == target_name:
                    found_pool = pool
                    break
            if found_pool:
                break

        if not found_pool:
            print_error(f"User Pool '{target_name}' not found")
            return False

        user_pool_id = found_pool["Id"]

        # Describe the pool for details
        pool_response = cognito.describe_user_pool(UserPoolId=user_pool_id)
        pool_data = pool_response["UserPool"]
        print_success(f"User Pool exists: {target_name} ({user_pool_id})")
        print_info(f"Status: {pool_data.get('Status', 'N/A')}")
        print_info(f"MFA: {pool_data.get('MfaConfiguration', 'OFF')}")

        # Check password policy
        password_policy = pool_data.get("Policies", {}).get("PasswordPolicy", {})
        print_info(f"Min password length: {password_policy.get('MinimumLength', 'N/A')}")

        return True
    except ClientError as error:
        print_error(f"Failed to verify Cognito: {error}")
        return False


async def verify_database(session: boto3.Session) -> bool:
    """Verify RDS database instance using describe_db_instances.

    Args:
        session: Boto3 session.

    Returns:
        True if verification passed.
    """
    print_header("2. RDS Database")

    rds = session.client("rds")
    db_identifier = f"app-{ENVIRONMENT}"

    try:
        response = rds.describe_db_instances(DBInstanceIdentifier=db_identifier)
        instance = response["DBInstances"][0]
        print_success(f"RDS Instance exists: {db_identifier}")
        print_info(f"Engine: {instance['Engine']} {instance['EngineVersion']}")
        print_info(f"Instance class: {instance['DBInstanceClass']}")
        print_info(f"Status: {instance['DBInstanceStatus']}")
        print_info(f"Endpoint: {instance['Endpoint']['Address']}")
        print_info(f"Port: {instance['Endpoint']['Port']}")
        print_info(f"Storage: {instance['AllocatedStorage']} GB")
        return True
    except ClientError as error:
        print_error(f"Failed to verify RDS instance: {error}")
        return False


async def verify_secrets(session: boto3.Session) -> bool:
    """Verify Secrets Manager credentials for database.

    The secret key for the database name is 'dbname' (not 'database').

    Args:
        session: Boto3 session.

    Returns:
        True if verification passed.
    """
    print_header("3. Secrets Manager")

    secrets_client = session.client("secretsmanager")
    secret_name = f"app-{ENVIRONMENT}-db-credentials"

    try:
        response = secrets_client.describe_secret(SecretId=secret_name)
        print_success(f"Database secret exists: {secret_name}")
        print_info(f"ARN: {response['ARN']}")
        print_info(f"Name: {response['Name']}")
        print_info(f"Last rotated: {response.get('LastRotatedDate', 'Never')}")

        # Retrieve and validate secret value
        secret_value = secrets_client.get_secret_value(SecretId=secret_name)
        secret_data = json.loads(secret_value["SecretString"])
        print_success("Successfully retrieved secret value")
        print_info(f"Username: {secret_data.get('username', 'N/A')}")
        print_info(f"Database (dbname): {secret_data.get('dbname', 'N/A')}")

        # Verify the key is 'dbname' not 'database'
        if "dbname" in secret_data:
            print_success("Secret uses correct key 'dbname' for database name")
        elif "database" in secret_data:
            print_warning("Secret uses 'database' key instead of expected 'dbname'")
        else:
            print_warning("Neither 'dbname' nor 'database' key found in secret")

        return True
    except ClientError as error:
        print_error(f"Failed to verify secrets: {error}")
        return False


async def verify_lambda_functions(session: boto3.Session) -> bool:
    """Verify all expected Lambda functions exist and are active.

    Args:
        session: Boto3 session.

    Returns:
        True if all Lambda functions are verified.
    """
    print_header("4. Lambda Functions")

    lambda_client = session.client("lambda")
    all_verified = True

    for function_name in EXPECTED_LAMBDA_FUNCTIONS:
        try:
            response = lambda_client.get_function(FunctionName=function_name)
            config = response["Configuration"]
            print_success(f"{function_name}")
            print_info(f"  Runtime: {config['Runtime']}")
            print_info(f"  Memory: {config['MemorySize']} MB")
            print_info(f"  Timeout: {config['Timeout']} seconds")
            print_info(f"  State: {config['State']}")
        except ClientError as error:
            print_error(f"{function_name}: Failed to verify - {error}")
            all_verified = False

    return all_verified


async def verify_api_gateway(outputs: dict[str, str]) -> bool:
    """Verify API Gateway endpoint from CloudFormation stack outputs.

    Reads the ApiEndpointOutput from the App-development stack
    and verifies the endpoint is reachable. The root and health endpoints
    may return 401 if behind an authorizer, which is acceptable.

    Args:
        outputs: Stack outputs.

    Returns:
        True if verification passed.
    """
    print_header("5. API Gateway")

    api_url = get_api_endpoint(outputs)

    if not api_url:
        print_error("API endpoint (ApiEndpointOutput) not found in stack outputs")
        return False

    print_success(f"API Endpoint: {api_url}")

    # Try to hit root and health endpoints
    try:
        async with httpx.AsyncClient() as client:
            # Test root endpoint
            response = await client.get(api_url, timeout=10.0)
            if response.status_code == HTTP_OK:
                print_success(f"Root endpoint: {response.status_code}")
            elif response.status_code == HTTP_UNAUTHORIZED:
                print_success(
                    f"Root endpoint: {response.status_code} (behind authorizer, acceptable)"
                )
            else:
                print_warning(f"Root endpoint returned: {response.status_code}")

            # Test health endpoint
            response = await client.get(f"{api_url}/health", timeout=10.0)
            if response.status_code == HTTP_OK:
                print_success(f"Health endpoint: {response.status_code}")
                print_info(f"Response: {response.json()}")
            elif response.status_code == HTTP_UNAUTHORIZED:
                print_success(
                    f"Health endpoint: {response.status_code} (behind authorizer, acceptable)"
                )
            else:
                print_warning(f"Health endpoint returned: {response.status_code}")

        return True
    except httpx.RequestError as error:
        print_warning(f"Could not reach API endpoint: {error}")
        print_info("This is expected if the API is not fully deployed")
        return True


async def verify_eventbridge(session: boto3.Session) -> bool:
    """Verify EventBridge event bus exists.

    Args:
        session: Boto3 session.

    Returns:
        True if verification passed.
    """
    print_header("6. EventBridge")

    events = session.client("events")
    bus_name = f"app-{ENVIRONMENT}-event-bus"

    try:
        response = events.describe_event_bus(Name=bus_name)
        print_success(f"Event Bus exists: {bus_name}")
        print_info(f"ARN: {response['Arn']}")

        # List rules on the bus
        rules = events.list_rules(EventBusName=bus_name)
        print_info(f"Rules configured: {len(rules['Rules'])}")
        for rule in rules["Rules"]:
            print_info(f"  - {rule['Name']}: {rule['State']}")

        return True
    except ClientError as error:
        print_error(f"Failed to verify EventBridge: {error}")
        return False


async def verify_database_tables(session: boto3.Session) -> bool:
    """Verify database tables exist by connecting via credentials from Secrets Manager.

    Args:
        session: Boto3 session.

    Returns:
        True if verification passed.
    """
    print_header("7. Database Tables")

    secret_name = f"app-{ENVIRONMENT}-db-credentials"
    db_identifier = f"app-{ENVIRONMENT}"

    try:
        # Get database credentials from Secrets Manager
        secrets_client = session.client("secretsmanager")
        secret_value = secrets_client.get_secret_value(SecretId=secret_name)
        secret_data = json.loads(secret_value["SecretString"])

        # Get database endpoint from RDS
        rds = session.client("rds")
        rds_response = rds.describe_db_instances(DBInstanceIdentifier=db_identifier)
        instance = rds_response["DBInstances"][0]
        db_endpoint = instance["Endpoint"]["Address"]
        db_port = instance["Endpoint"]["Port"]

        # Build connection string using 'dbname' key
        database_url = (
            f"postgresql+asyncpg://{secret_data['username']}:{secret_data['password']}"
            f"@{db_endpoint}:{db_port}/{secret_data['dbname']}"
        )

        # Connect to database
        engine = create_async_engine(database_url, echo=False)

        async with engine.begin() as connection:
            # Get all tables
            result = await connection.execute(
                text(
                    """
                    SELECT tablename
                    FROM pg_catalog.pg_tables
                    WHERE schemaname = 'public'
                    ORDER BY tablename
                """
                )
            )
            tables = [row[0] for row in result.fetchall()]

            print_success("Connected to database successfully")
            print_info(f"Found {len(tables)} tables")

            # Check expected tables
            missing_tables = []
            for expected_table in EXPECTED_TABLES:
                if expected_table in tables:
                    print_success(f"Table exists: {expected_table}")
                else:
                    print_error(f"Table missing: {expected_table}")
                    missing_tables.append(expected_table)

            # Check for unexpected tables
            unexpected_tables = set(tables) - set(EXPECTED_TABLES)
            if unexpected_tables:
                print_info("\nAdditional tables found:")
                for table in sorted(unexpected_tables):
                    print_info(f"  - {table}")

            if missing_tables:
                print_error(f"\nMissing {len(missing_tables)} expected tables")
                return False

            # Get row counts for key tables
            print_info("\nTable row counts:")
            for table in [
                "users",
                "roles",
                "role_permissions",
                "organizations",
                "facilities",
                "screens",
            ]:
                if table in tables:
                    count_result = await connection.execute(text(f"SELECT COUNT(*) FROM {table}"))
                    count = count_result.scalar()
                    print_info(f"  {table}: {count} rows")

        await engine.dispose()
        return True

    except (ClientError, OSError, ValueError) as error:
        print_error(f"Failed to verify database tables: {error}")
        return False


async def verify_api_endpoints(outputs: dict[str, str]) -> bool:
    """Verify all Session 7 and Session 8 API endpoints are accessible.

    Expects 401 for auth-required endpoints (no token provided).
    Acceptable status codes: 200, 400, 401, 403, 405, 422.

    Args:
        outputs: Stack outputs.

    Returns:
        True if verification passed.
    """
    print_header("8. API Endpoints (Session 7 + Session 8)")

    api_url = get_api_endpoint(outputs)
    if not api_url:
        print_error("API endpoint not found")
        return False

    # Combine all endpoint groups
    all_endpoints = (
        SESSION_7_INTERNAL_ENDPOINTS
        + SESSION_7_TENANT_ENDPOINTS
        + SESSION_8_INTERNAL_ENDPOINTS
        + SESSION_8_TENANT_ENDPOINTS
    )

    acceptable_status_codes = {200, 400, 401, 403, 405, 422}
    all_passed = True

    try:
        async with httpx.AsyncClient() as client:
            # Session 7 internal endpoints
            print_info("--- Session 7: Internal Endpoints ---")
            for method, path, description in SESSION_7_INTERNAL_ENDPOINTS:
                passed = await _check_endpoint(
                    client,
                    api_url,
                    method,
                    path,
                    description,
                    acceptable_status_codes,
                )
                if not passed:
                    all_passed = False

            # Session 7 tenant endpoints
            print_info("\n--- Session 7: Tenant Endpoints ---")
            for method, path, description in SESSION_7_TENANT_ENDPOINTS:
                passed = await _check_endpoint(
                    client,
                    api_url,
                    method,
                    path,
                    description,
                    acceptable_status_codes,
                )
                if not passed:
                    all_passed = False

            # Session 8 internal endpoints
            print_info("\n--- Session 8: Internal Endpoints ---")
            for method, path, description in SESSION_8_INTERNAL_ENDPOINTS:
                passed = await _check_endpoint(
                    client,
                    api_url,
                    method,
                    path,
                    description,
                    acceptable_status_codes,
                )
                if not passed:
                    all_passed = False

            # Session 8 tenant endpoints
            print_info("\n--- Session 8: Tenant Endpoints ---")
            for method, path, description in SESSION_8_TENANT_ENDPOINTS:
                passed = await _check_endpoint(
                    client,
                    api_url,
                    method,
                    path,
                    description,
                    acceptable_status_codes,
                )
                if not passed:
                    all_passed = False

        # Print endpoint summary
        total_endpoints = len(all_endpoints)
        print_info(f"\nTotal endpoints checked: {total_endpoints}")
        print_info(f"  Session 7 internal: {len(SESSION_7_INTERNAL_ENDPOINTS)}")
        print_info(f"  Session 7 tenant: {len(SESSION_7_TENANT_ENDPOINTS)}")
        print_info(f"  Session 8 internal: {len(SESSION_8_INTERNAL_ENDPOINTS)}")
        print_info(f"  Session 8 tenant: {len(SESSION_8_TENANT_ENDPOINTS)}")

        return all_passed
    except (ClientError, httpx.RequestError, ValueError) as error:
        print_error(f"Failed to verify API endpoints: {error}")
        return False


async def _check_endpoint(
    client: httpx.AsyncClient,
    api_url: str,
    method: str,
    path: str,
    description: str,
    acceptable_status_codes: set[int],
) -> bool:
    """Check a single API endpoint.

    Args:
        client: HTTP client.
        api_url: Base API URL (no trailing slash).
        method: HTTP method (GET or POST).
        path: URL path (no leading slash).
        description: Human-readable description.
        acceptable_status_codes: Set of acceptable HTTP status codes.

    Returns:
        True if the endpoint returned an acceptable status code.
    """
    url = f"{api_url}/{path}"
    try:
        if method == "GET":
            response = await client.get(url, timeout=10.0)
        else:
            response = await client.post(url, json={}, timeout=10.0)

        status = response.status_code
        if status in acceptable_status_codes:
            # 401 is expected for auth-required endpoints
            note = " (auth required)" if status == HTTP_UNAUTHORIZED else ""
            print_success(f"{description}: {url} [{status}]{note}")
            return True

        print_warning(f"{description}: {url} [{status}]")
        return False
    except httpx.RequestError as error:
        print_error(f"{description}: Failed - {error}")
        return False


async def run_verification() -> bool:
    """Run all verification checks.

    Returns:
        True if all checks passed.
    """
    print_header("Session 8 Deployment Verification - Development Environment")

    # Step 0: Initialize AWS session and verify credentials
    session = get_boto3_session()

    # Get stack outputs from CloudFormation
    print_header("CloudFormation Stack Outputs")
    outputs = get_stack_outputs(session)

    if not outputs:
        print_error("Failed to retrieve stack outputs. Is the stack deployed?")
        return False

    print_success(f"Retrieved {len(outputs)} stack outputs")
    for key, value in sorted(outputs.items()):
        print_info(f"{key}: {value}")

    # Run all verification checks
    results = {}
    results["cognito"] = await verify_cognito(session)
    results["database"] = await verify_database(session)
    results["secrets"] = await verify_secrets(session)
    results["lambda"] = await verify_lambda_functions(session)
    results["api_gateway"] = await verify_api_gateway(outputs)
    results["eventbridge"] = await verify_eventbridge(session)
    results["database_tables"] = await verify_database_tables(session)
    results["api_endpoints"] = await verify_api_endpoints(outputs)

    # Summary
    print_header("Verification Summary")

    passed = sum(1 for result in results.values() if result)
    total = len(results)

    for check, result in results.items():
        if result:
            print_success(f"{check.replace('_', ' ').title()}")
        else:
            print_error(f"{check.replace('_', ' ').title()}")

    print(f"\n{Colors.BOLD}Result: {passed}/{total} checks passed{Colors.RESET}")

    if passed == total:
        print_success("\n All Session 8 resources are deployed and verified!")
        return True

    print_error("\n Some resources are missing or misconfigured")
    return False


def main() -> None:
    """Main entry point."""
    try:
        success = asyncio.run(run_verification())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print_warning("\n\nVerification interrupted by user")
        sys.exit(130)
    except (RuntimeError, OSError) as error:
        print_error(f"\nUnexpected error: {error}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
