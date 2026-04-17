#!/usr/bin/env python3
"""CDK application entry point."""

import os
from datetime import UTC, datetime

import aws_cdk as cdk
from aws_cdk import aws_logs as logs

from stacks.api_stack import ApiStack

app = cdk.App()

# Get environment from context or environment variable
environment = (
    app.node.try_get_context("environment") or os.environ.get("CDK_ENVIRONMENT") or "development"
)

# Get account and region from context or environment
account = (
    app.node.try_get_context("account")
    or os.environ.get("CDK_DEFAULT_ACCOUNT")
    or os.environ.get("AWS_ACCOUNT_ID")
)

region = (
    app.node.try_get_context("region")
    or os.environ.get("CDK_DEFAULT_REGION")
    or os.environ.get("AWS_REGION")
    or "us-east-1"
)

# Environment-specific configuration
environment_config = {
    "development": {
        "log_retention_days": logs.RetentionDays.ONE_WEEK,
        "enable_monitoring": False,
        "enable_backups": False,
        "deletion_protection": False,
        "use_vpc": False,
        # RDS PostgreSQL
        "use_aurora": False,
        "rds_instance_class": "t4g.micro",
        "backup_retention_days": 1,
        "enable_rds_proxy": False,
        # Cognito
        "cognito_self_signup": True,
        "cognito_mfa_required": False,
        "cognito_strict_password": False,
        "cognito_access_token_minutes": 60,
        "cognito_refresh_token_days": 30,
    },
    "testing": {
        "log_retention_days": logs.RetentionDays.TWO_WEEKS,
        "enable_monitoring": True,
        "enable_backups": False,
        "deletion_protection": False,
        "use_vpc": False,
        # RDS PostgreSQL
        "use_aurora": False,
        "rds_instance_class": "t4g.micro",
        "backup_retention_days": 3,
        "enable_rds_proxy": False,
        # Cognito
        "cognito_self_signup": True,
        "cognito_mfa_required": False,
        "cognito_strict_password": False,
        "cognito_access_token_minutes": 60,
        "cognito_refresh_token_days": 30,
    },
    "demo": {
        "log_retention_days": logs.RetentionDays.ONE_MONTH,
        "enable_monitoring": True,
        "enable_backups": True,
        "deletion_protection": False,
        "use_vpc": True,
        # Aurora Serverless v2
        "use_aurora": True,
        "aurora_max_acu": 2,
        "backup_retention_days": 7,
        "enable_rds_proxy": True,
        # Cognito
        "cognito_self_signup": False,
        "cognito_mfa_required": False,
        "cognito_strict_password": True,
        "cognito_access_token_minutes": 30,
        "cognito_refresh_token_days": 7,
    },
    "production": {
        "log_retention_days": logs.RetentionDays.THREE_MONTHS,
        "enable_monitoring": True,
        "enable_backups": True,
        "deletion_protection": True,
        "use_vpc": True,
        # Aurora Serverless v2
        "use_aurora": True,
        "aurora_max_acu": 8,
        "backup_retention_days": 35,
        "enable_rds_proxy": True,
        # Cognito
        "cognito_self_signup": False,
        "cognito_mfa_required": True,
        "cognito_strict_password": True,
        "cognito_access_token_minutes": 15,
        "cognito_refresh_token_days": 1,
    },
}

config = environment_config[environment]

ApiStack(
    app,
    f"App-{environment}",
    env=cdk.Environment(account=account, region=region),
    environment=environment,
    config=config,
)

# Apply tags to all resources
cdk.Tags.of(app).add("Project", "App")
cdk.Tags.of(app).add("ManagedBy", "CDK")
cdk.Tags.of(app).add("Environment", environment)
cdk.Tags.of(app).add("CostCenter", f"App-{environment}")

# Add deployment timestamp
cdk.Tags.of(app).add("DeployedAt", datetime.now(UTC).isoformat())

app.synth()
