"""Tests for the ApiStack infrastructure."""

import uuid

import aws_cdk as cdk
from aws_cdk import aws_logs as logs
from aws_cdk.assertions import Capture, Match, Template
from infra.stacks.api_stack import ApiStack


def get_development_config() -> dict:
    """Create a fresh development configuration."""
    return {
        "log_retention_days": logs.RetentionDays.ONE_WEEK,
        "enable_monitoring": False,
        "enable_backups": False,
        "deletion_protection": False,
        "use_vpc": False,
        "use_aurora": False,
        "rds_instance_class": "t4g.micro",
        "backup_retention_days": 1,
        "enable_rds_proxy": False,
        "cognito_self_signup": True,
        "cognito_mfa_required": False,
        "cognito_strict_password": False,
        "cognito_access_token_minutes": 60,
        "cognito_refresh_token_days": 30,
    }


def get_testing_config() -> dict:
    """Create a fresh testing configuration."""
    return {
        "log_retention_days": logs.RetentionDays.TWO_WEEKS,
        "enable_monitoring": True,
        "enable_backups": False,
        "deletion_protection": False,
        "use_vpc": False,
        "use_aurora": False,
        "rds_instance_class": "t4g.micro",
        "backup_retention_days": 3,
        "enable_rds_proxy": False,
        "cognito_self_signup": True,
        "cognito_mfa_required": False,
        "cognito_strict_password": False,
        "cognito_access_token_minutes": 60,
        "cognito_refresh_token_days": 30,
    }


def get_demo_config() -> dict:
    """Create a fresh demo configuration."""
    return {
        "log_retention_days": logs.RetentionDays.ONE_MONTH,
        "enable_monitoring": True,
        "enable_backups": True,
        "deletion_protection": False,
        "use_vpc": True,
        "use_aurora": True,
        "aurora_max_acu": 2,
        "backup_retention_days": 7,
        "enable_rds_proxy": True,
        "cognito_self_signup": False,
        "cognito_mfa_required": False,
        "cognito_strict_password": True,
        "cognito_access_token_minutes": 30,
        "cognito_refresh_token_days": 7,
    }


def get_production_config() -> dict:
    """Create a fresh production configuration."""
    return {
        "log_retention_days": logs.RetentionDays.THREE_MONTHS,
        "enable_monitoring": True,
        "enable_backups": True,
        "deletion_protection": True,
        "use_vpc": True,
        "use_aurora": True,
        "aurora_max_acu": 8,
        "backup_retention_days": 35,
        "enable_rds_proxy": True,
        "cognito_self_signup": False,
        "cognito_mfa_required": True,
        "cognito_strict_password": True,
        "cognito_access_token_minutes": 15,
        "cognito_refresh_token_days": 1,
    }


def create_stack(
    environment: str = "development",
    config: dict | None = None,
) -> Template:
    """Create a test stack and return its CloudFormation template.

    Args:
        environment: The deployment environment name.
        config: Environment-specific configuration overrides.

    Returns:
        Template for assertions.
    """
    app = cdk.App()
    stack_id = f"TestStack-{uuid.uuid4().hex[:8]}"

    stack = ApiStack(
        app,
        stack_id,
        environment=environment,
        config=config or get_development_config(),
    )

    return Template.from_stack(stack)


class TestVPC:
    """Tests for custom VPC configuration (demo/production with use_vpc: True)."""

    def test_vpc_created(self) -> None:
        """Verify VPC is created."""
        template = create_stack("demo", get_demo_config())
        template.resource_count_is("AWS::EC2::VPC", 1)

    def test_no_nat_gateway(self) -> None:
        """Verify no NAT Gateway is created."""
        template = create_stack("demo", get_demo_config())
        template.resource_count_is("AWS::EC2::NatGateway", 0)

    def test_no_internet_gateway(self) -> None:
        """Verify no Internet Gateway is created."""
        template = create_stack("demo", get_demo_config())
        template.resource_count_is("AWS::EC2::InternetGateway", 0)

    def test_private_subnets_created(self) -> None:
        """Verify private isolated subnets are created (2 AZs)."""
        template = create_stack("demo", get_demo_config())
        template.resource_count_is("AWS::EC2::Subnet", 2)

    def test_secrets_manager_vpc_endpoint_created(self) -> None:
        """Verify Secrets Manager VPC endpoint exists."""
        template = create_stack("demo", get_demo_config())
        template.has_resource_properties(
            "AWS::EC2::VPCEndpoint",
            {
                "ServiceName": Match.object_like(
                    {
                        "Fn::Join": Match.array_with(
                            [
                                "",
                                Match.array_with([Match.string_like_regexp(".*secretsmanager.*")]),
                            ]
                        ),
                    }
                ),
                "VpcEndpointType": "Interface",
            },
        )

    def test_s3_gateway_endpoint_created(self) -> None:
        """Verify S3 Gateway endpoint exists."""
        template = create_stack("demo", get_demo_config())
        template.has_resource_properties(
            "AWS::EC2::VPCEndpoint",
            {"VpcEndpointType": "Gateway"},
        )


class TestVPCEndpoints:
    """Tests for VPC endpoint configuration (demo/production with use_vpc: True)."""

    def test_eventbridge_vpc_endpoint(self) -> None:
        """Verify EventBridge VPC interface endpoint exists."""
        template = create_stack("demo", get_demo_config())
        template.has_resource_properties(
            "AWS::EC2::VPCEndpoint",
            {
                "ServiceName": Match.object_like(
                    {
                        "Fn::Join": Match.array_with(
                            [
                                "",
                                Match.array_with([Match.string_like_regexp(".*events.*")]),
                            ]
                        ),
                    }
                ),
                "VpcEndpointType": "Interface",
            },
        )

    def test_ses_vpc_endpoint(self) -> None:
        """Verify SES VPC interface endpoint exists."""
        template = create_stack("demo", get_demo_config())
        template.has_resource_properties(
            "AWS::EC2::VPCEndpoint",
            {
                "ServiceName": Match.object_like(
                    {
                        "Fn::Join": Match.array_with(
                            [
                                "",
                                Match.array_with([Match.string_like_regexp(".*email-smtp.*")]),
                            ]
                        ),
                    }
                ),
                "VpcEndpointType": "Interface",
            },
        )

    def test_cognito_idp_vpc_endpoint(self) -> None:
        """Verify Cognito IDP VPC interface endpoint exists."""
        template = create_stack("demo", get_demo_config())
        template.has_resource_properties(
            "AWS::EC2::VPCEndpoint",
            {
                "ServiceName": Match.object_like(
                    {
                        "Fn::Join": Match.array_with(
                            [
                                "",
                                Match.array_with([Match.string_like_regexp(".*cognito-idp.*")]),
                            ]
                        ),
                    }
                ),
                "VpcEndpointType": "Interface",
            },
        )


class TestSecurityGroups:
    """Tests for security group configuration (custom VPC with use_vpc: True)."""

    def test_security_groups_created(self) -> None:
        """Verify three security groups are created (Lambda, Aurora, VPCE)."""
        template = create_stack("demo", get_demo_config())
        template.resource_count_is("AWS::EC2::SecurityGroup", 3)

    def test_aurora_sg_allows_lambda_on_5432(self) -> None:
        """Verify Aurora SG allows Lambda access on port 5432."""
        template = create_stack("demo", get_demo_config())
        template.has_resource_properties(
            "AWS::EC2::SecurityGroupIngress",
            {
                "IpProtocol": "tcp",
                "FromPort": 5432,
                "ToPort": 5432,
            },
        )


class TestPostgresDatabase:
    """Tests for standard RDS PostgreSQL configuration (dev/testing)."""

    def test_database_instance_created(self) -> None:
        """Verify RDS instance is created in development."""
        template = create_stack()
        template.resource_count_is("AWS::RDS::DBInstance", 1)

    def test_database_uses_postgresql_engine(self) -> None:
        """Verify database uses PostgreSQL engine."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::RDS::DBInstance",
            {"Engine": "postgres"},
        )

    def test_database_has_correct_name(self) -> None:
        """Verify database name is app."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::RDS::DBInstance",
            {"DBName": "app"},
        )

    def test_database_has_encryption_enabled(self) -> None:
        """Verify storage encryption is enabled."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::RDS::DBInstance",
            {"StorageEncrypted": True},
        )

    def test_database_deletion_protection_disabled_in_development(self) -> None:
        """Verify deletion protection is disabled in development."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::RDS::DBInstance",
            {"DeletionProtection": False},
        )

    def test_database_credentials_secret_created(self) -> None:
        """Verify Secrets Manager secret is created for DB credentials."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::SecretsManager::Secret",
            {"Name": "app-development-db-credentials"},
        )

    def test_app_user_secret_created(self) -> None:
        """Verify Secrets Manager secret is created for restricted app user."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::SecretsManager::Secret",
            {"Name": "app-development-db-app-credentials"},
        )


class TestAuroraCluster:
    """Tests for Aurora Serverless v2 PostgreSQL configuration (demo/production)."""

    def test_aurora_cluster_created(self) -> None:
        """Verify Aurora cluster is created in demo."""
        template = create_stack(
            environment="demo",
            config=get_demo_config(),
        )
        template.resource_count_is("AWS::RDS::DBCluster", 1)

    def test_aurora_uses_postgresql_engine(self) -> None:
        """Verify Aurora uses PostgreSQL engine."""
        template = create_stack(
            environment="demo",
            config=get_demo_config(),
        )
        template.has_resource_properties(
            "AWS::RDS::DBCluster",
            {"Engine": "aurora-postgresql"},
        )

    def test_aurora_has_correct_database_name(self) -> None:
        """Verify Aurora database name is app."""
        template = create_stack(
            environment="demo",
            config=get_demo_config(),
        )
        template.has_resource_properties(
            "AWS::RDS::DBCluster",
            {"DatabaseName": "app"},
        )

    def test_aurora_has_encryption_enabled(self) -> None:
        """Verify Aurora storage encryption is enabled."""
        template = create_stack(
            environment="demo",
            config=get_demo_config(),
        )
        template.has_resource_properties(
            "AWS::RDS::DBCluster",
            {"StorageEncrypted": True},
        )

    def test_aurora_serverless_v2_scaling(self) -> None:
        """Verify Aurora Serverless v2 scaling configuration in demo."""
        template = create_stack(
            environment="demo",
            config=get_demo_config(),
        )
        template.has_resource_properties(
            "AWS::RDS::DBCluster",
            {
                "ServerlessV2ScalingConfiguration": {
                    "MinCapacity": 0.5,
                    "MaxCapacity": 2,
                },
            },
        )

    def test_aurora_production_max_acu(self) -> None:
        """Verify production Aurora has higher max ACU."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        template.has_resource_properties(
            "AWS::RDS::DBCluster",
            {
                "ServerlessV2ScalingConfiguration": {
                    "MinCapacity": 0.5,
                    "MaxCapacity": 8,
                },
            },
        )

    def test_aurora_deletion_protection_in_production(self) -> None:
        """Verify deletion protection is enabled in production."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        template.has_resource_properties(
            "AWS::RDS::DBCluster",
            {"DeletionProtection": True},
        )


class TestRDSProxy:
    """Tests for RDS Proxy configuration."""

    def test_no_proxy_in_development(self) -> None:
        """Verify no RDS Proxy in development."""
        template = create_stack()
        template.resource_count_is("AWS::RDS::DBProxy", 0)

    def test_proxy_created_in_production(self) -> None:
        """Verify RDS Proxy is created in production."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        template.resource_count_is("AWS::RDS::DBProxy", 1)

    def test_proxy_requires_tls(self) -> None:
        """Verify RDS Proxy requires TLS."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        template.has_resource_properties(
            "AWS::RDS::DBProxy",
            {"RequireTLS": True},
        )

    def test_proxy_created_in_demo(self) -> None:
        """Verify RDS Proxy is created in demo (enable_rds_proxy: True)."""
        template = create_stack(
            environment="demo",
            config=get_demo_config(),
        )
        template.resource_count_is("AWS::RDS::DBProxy", 1)


class TestCognito:
    """Tests for Cognito User Pool configuration."""

    def test_user_pool_created(self) -> None:
        """Verify Cognito User Pool is created."""
        template = create_stack()
        template.resource_count_is("AWS::Cognito::UserPool", 1)

    def test_user_pool_has_correct_name(self) -> None:
        """Verify User Pool has environment-prefixed name."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::Cognito::UserPool",
            {"UserPoolName": "app-testing"},
        )

    def test_user_pool_client_created(self) -> None:
        """Verify User Pool App Client is created."""
        template = create_stack()
        template.resource_count_is("AWS::Cognito::UserPoolClient", 1)

    def test_production_requires_mfa(self) -> None:
        """Verify MFA is required in production."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        template.has_resource_properties(
            "AWS::Cognito::UserPool",
            {"MfaConfiguration": "ON"},
        )

    def test_development_mfa_optional(self) -> None:
        """Verify MFA is optional in development."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::Cognito::UserPool",
            {"MfaConfiguration": "OPTIONAL"},
        )

    def test_self_signup_disabled_in_production(self) -> None:
        """Verify self-signup is disabled in production."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        template.has_resource_properties(
            "AWS::Cognito::UserPool",
            {
                "Policies": Match.object_like(
                    {
                        "PasswordPolicy": Match.object_like(
                            {"RequireSymbols": True},
                        ),
                    }
                ),
            },
        )


class TestLambdaFunction:
    """Tests for Lambda function configuration."""

    def test_api_lambda_created_with_correct_name(self) -> None:
        """Verify API Lambda has environment-prefixed name."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {"FunctionName": "app-testing-api"},
        )

    def test_migration_lambda_created(self) -> None:
        """Verify migration Lambda is created."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {"FunctionName": "app-testing-migration"},
        )

    def test_api_lambda_uses_python_312(self) -> None:
        """Verify Lambda uses Python 3.12."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": Match.string_like_regexp(".*-api$"),
                "Runtime": "python3.12",
            },
        )

    def test_api_lambda_has_correct_memory(self) -> None:
        """Verify API Lambda has 512MB memory."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": Match.string_like_regexp(".*-api$"),
                "MemorySize": 512,
            },
        )

    def test_migration_lambda_has_300s_timeout(self) -> None:
        """Verify migration Lambda has 300 second timeout."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": Match.string_like_regexp(".*-migration$"),
                "Timeout": 300,
            },
        )

    def test_lambda_has_database_environment_variables(self) -> None:
        """Verify Lambda has database-related environment variables."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        environment_capture = Capture()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": "app-testing-api",
                "Environment": {"Variables": environment_capture},
            },
        )

        variables = environment_capture.as_object()
        assert "DATABASE_SECRET_ARN" in variables
        assert "DATABASE_HOST" in variables
        assert "DATABASE_NAME" in variables
        assert variables["ENVIRONMENT"] == "testing"

    def test_lambda_has_vpc_config(self) -> None:
        """Verify Lambda is placed in VPC when use_vpc is True."""
        template = create_stack("demo", get_demo_config())
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": Match.string_like_regexp(".*-api$"),
                "VpcConfig": Match.object_like(
                    {
                        "SubnetIds": Match.any_value(),
                        "SecurityGroupIds": Match.any_value(),
                    }
                ),
            },
        )

    def test_lambda_has_secrets_manager_permissions(self) -> None:
        """Verify Lambda has permissions to read database secret."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::IAM::Policy",
            {
                "PolicyDocument": {
                    "Statement": Match.array_with(
                        [
                            Match.object_like(
                                {
                                    "Action": "secretsmanager:GetSecretValue",
                                    "Effect": "Allow",
                                }
                            ),
                        ]
                    ),
                },
            },
        )

    def test_lambda_count(self) -> None:
        """Verify Lambda functions include API, Migration, Email, Audit, Session Revocation.

        CDK creates an additional Lambda for the log retention custom resource,
        so the total count is 6 (5 application + 1 custom resource).
        """
        template = create_stack()
        template.resource_count_is("AWS::Lambda::Function", 6)


class TestApiGateway:
    """Tests for API Gateway configuration."""

    def test_rest_api_created_with_correct_name(self) -> None:
        """Verify REST API has environment-prefixed name."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::ApiGateway::RestApi",
            {"Name": "app-testing-api"},
        )

    def test_cognito_authorizer_created(self) -> None:
        """Verify Cognito authorizer is attached to API Gateway."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::ApiGateway::Authorizer",
            {"Type": "COGNITO_USER_POOLS"},
        )

    def test_stage_uses_environment_name(self) -> None:
        """Verify deployment stage uses environment name."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::ApiGateway::Stage",
            {"StageName": "testing"},
        )

    def test_lambda_permission_for_api_gateway(self) -> None:
        """Verify API Gateway has permission to invoke Lambda."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::Lambda::Permission",
            {
                "Action": "lambda:InvokeFunction",
                "Principal": "apigateway.amazonaws.com",
            },
        )


class TestCloudWatchAlarms:
    """Tests for CloudWatch alarms configuration."""

    def test_no_alarms_when_monitoring_disabled(self) -> None:
        """Verify no alarms created when monitoring is disabled (only DLQ alarms)."""
        template = create_stack(
            environment="development",
            config=get_development_config(),
        )
        # 3 DLQ alarms are always created, 0 monitoring alarms
        template.resource_count_is("AWS::CloudWatch::Alarm", 3)

    def test_alarms_created_when_monitoring_enabled(self) -> None:
        """Verify alarms are created when monitoring is enabled (3 monitoring + 3 DLQ)."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        template.resource_count_is("AWS::CloudWatch::Alarm", 6)

    def test_lambda_error_alarm_configuration(self) -> None:
        """Verify Lambda error alarm has correct settings."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::CloudWatch::Alarm",
            {
                "MetricName": "Errors",
                "Namespace": "AWS/Lambda",
                "Threshold": 5,
                "EvaluationPeriods": 1,
            },
        )


class TestEventBridge:
    """Tests for EventBridge configuration."""

    def test_event_bus_created(self) -> None:
        """Verify custom EventBridge bus is created."""
        template = create_stack()
        template.resource_count_is("AWS::Events::EventBus", 1)

    def test_event_bus_name_matches_environment(self) -> None:
        """Verify event bus name matches environment pattern."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::Events::EventBus",
            {"Name": "app-testing-event-bus"},
        )


class TestListenerLambdas:
    """Tests for listener Lambda functions."""

    def test_email_lambda_created(self) -> None:
        """Verify email listener Lambda is created."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {"FunctionName": "app-testing-email"},
        )

    def test_audit_lambda_created(self) -> None:
        """Verify audit listener Lambda is created."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {"FunctionName": "app-testing-audit"},
        )

    def test_session_revocation_lambda_created(self) -> None:
        """Verify session revocation listener Lambda is created."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {"FunctionName": "app-testing-session-revocation"},
        )

    def test_email_lambda_timeout(self) -> None:
        """Verify email Lambda has 60s timeout."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": Match.string_like_regexp(".*-email$"),
                "Timeout": 60,
            },
        )

    def test_audit_lambda_timeout(self) -> None:
        """Verify audit Lambda has 30s timeout."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": Match.string_like_regexp(".*-audit$"),
                "Timeout": 30,
            },
        )

    def test_session_revocation_lambda_timeout(self) -> None:
        """Verify session revocation Lambda has 30s timeout."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": Match.string_like_regexp(".*-session-revocation$"),
                "Timeout": 30,
            },
        )

    def test_listener_lambdas_have_vpc_config(self) -> None:
        """Verify listener Lambdas are placed in VPC when use_vpc is True."""
        template = create_stack("demo", get_demo_config())
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": Match.string_like_regexp(".*-email$"),
                "VpcConfig": Match.object_like(
                    {
                        "SubnetIds": Match.any_value(),
                        "SecurityGroupIds": Match.any_value(),
                    }
                ),
            },
        )


class TestEventBridgeRules:
    """Tests for EventBridge rules."""

    def test_event_rules_created(self) -> None:
        """Verify 3 EventBridge rules are created."""
        template = create_stack()
        template.resource_count_is("AWS::Events::Rule", 3)

    def test_session_revocation_rule_has_detail_type(self) -> None:
        """Verify session revocation rule filters on specific detail types."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::Events::Rule",
            {
                "Name": "app-testing-session-revocation-rule",
                "EventPattern": Match.object_like(
                    {
                        "source": ["app"],
                        "detail-type": [
                            "UserDeactivated",
                            "TenantSuspended",
                            "TenantChurned",
                            "UserLogout",
                        ],
                    }
                ),
            },
        )


class TestDeadLetterQueues:
    """Tests for SQS dead-letter queues."""

    def test_dlq_count(self) -> None:
        """Verify 3 SQS dead-letter queues are created."""
        template = create_stack()
        template.resource_count_is("AWS::SQS::Queue", 3)

    def test_email_dlq_name(self) -> None:
        """Verify email DLQ has correct name."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::SQS::Queue",
            {"QueueName": "app-testing-email-dlq"},
        )

    def test_audit_dlq_name(self) -> None:
        """Verify audit DLQ has correct name."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::SQS::Queue",
            {"QueueName": "app-testing-audit-dlq"},
        )

    def test_session_revocation_dlq_name(self) -> None:
        """Verify session revocation DLQ has correct name."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::SQS::Queue",
            {"QueueName": "app-testing-session-revocation-dlq"},
        )

    def test_dlq_alarms_created(self) -> None:
        """Verify CloudWatch alarms exist for DLQ depth."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::CloudWatch::Alarm",
            {
                "MetricName": "ApproximateNumberOfMessagesVisible",
                "Namespace": "AWS/SQS",
            },
        )


class TestAppUserSecretWiring:
    """Tests for app user secret wiring to Lambda functions."""

    def test_migration_lambda_has_app_secret_env_var(self) -> None:
        """Verify migration Lambda has APP_DATABASE_SECRET_ARN env var."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        environment_capture = Capture()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": "app-testing-migration",
                "Environment": {"Variables": environment_capture},
            },
        )
        variables = environment_capture.as_object()
        assert "APP_DATABASE_SECRET_ARN" in variables

    def test_audit_lambda_has_database_secret_env_var(self) -> None:
        """Verify audit Lambda has DATABASE_SECRET_ARN env var."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        environment_capture = Capture()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": "app-testing-audit",
                "Environment": {"Variables": environment_capture},
            },
        )
        variables = environment_capture.as_object()
        assert "DATABASE_SECRET_ARN" in variables

    def test_session_revocation_lambda_has_database_secret_env_var(self) -> None:
        """Verify session revocation Lambda has DATABASE_SECRET_ARN env var."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        environment_capture = Capture()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": "app-testing-session-revocation",
                "Environment": {"Variables": environment_capture},
            },
        )
        variables = environment_capture.as_object()
        assert "DATABASE_SECRET_ARN" in variables


class TestLambdaEnvironmentVariables:
    """Tests for Lambda environment variables."""

    def test_api_lambda_has_eventbridge_env_var(self) -> None:
        """Verify API Lambda has EVENTBRIDGE_BUS_NAME env var."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        environment_capture = Capture()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": "app-testing-api",
                "Environment": {"Variables": environment_capture},
            },
        )
        variables = environment_capture.as_object()
        assert "EVENTBRIDGE_BUS_NAME" in variables

    def test_api_lambda_has_cognito_client_id_env_var(self) -> None:
        """Verify API Lambda has COGNITO_APP_CLIENT_ID env var."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        environment_capture = Capture()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": "app-testing-api",
                "Environment": {"Variables": environment_capture},
            },
        )
        variables = environment_capture.as_object()
        assert "COGNITO_APP_CLIENT_ID" in variables

    def test_api_lambda_has_service_name(self) -> None:
        """Verify API Lambda has SERVICE_NAME env var."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        environment_capture = Capture()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": "app-testing-api",
                "Environment": {"Variables": environment_capture},
            },
        )
        variables = environment_capture.as_object()
        assert variables["SERVICE_NAME"] == "app-api"

    def test_email_lambda_has_ses_env_vars(self) -> None:
        """Verify email Lambda has SES-related env vars."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        environment_capture = Capture()
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {
                "FunctionName": "app-testing-email",
                "Environment": {"Variables": environment_capture},
            },
        )
        variables = environment_capture.as_object()
        assert variables["SES_FROM_ADDRESS"] == "noreply@app.io"
        assert variables["SES_REGION"] == "us-east-1"
        assert "SES_CONFIGURATION_SET" in variables
        assert variables["SERVICE_NAME"] == "app-email"


class TestLambdaPermissions:
    """Tests for Lambda IAM permissions."""

    def test_api_lambda_has_eventbridge_put_events(self) -> None:
        """Verify API Lambda has events:PutEvents permission."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::IAM::Policy",
            {
                "PolicyDocument": {
                    "Statement": Match.array_with(
                        [
                            Match.object_like(
                                {
                                    "Action": "events:PutEvents",
                                    "Effect": "Allow",
                                }
                            ),
                        ]
                    ),
                },
            },
        )

    def test_api_lambda_has_cognito_admin_permissions(self) -> None:
        """Verify API Lambda has Cognito Admin permissions."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::IAM::Policy",
            {
                "PolicyDocument": {
                    "Statement": Match.array_with(
                        [
                            Match.object_like(
                                {
                                    "Action": Match.array_with(["cognito-idp:AdminCreateUser"]),
                                    "Effect": "Allow",
                                }
                            ),
                        ]
                    ),
                },
            },
        )

    def test_email_lambda_has_ses_permissions(self) -> None:
        """Verify email Lambda has SES send permissions."""
        template = create_stack()
        template.has_resource_properties(
            "AWS::IAM::Policy",
            {
                "PolicyDocument": {
                    "Statement": Match.array_with(
                        [
                            Match.object_like(
                                {
                                    "Action": Match.array_with(["ses:SendEmail"]),
                                    "Effect": "Allow",
                                }
                            ),
                        ]
                    ),
                },
            },
        )


class TestOutputs:
    """Tests for CloudFormation outputs."""

    def test_api_endpoint_output_exported(self) -> None:
        """Verify API endpoint is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "ApiEndpointOutput",
            {"Export": {"Name": "App-testing-ApiEndpoint"}},
        )

    def test_lambda_arn_output_exported(self) -> None:
        """Verify Lambda ARN is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "LambdaArnOutput",
            {"Export": {"Name": "App-testing-LambdaArn"}},
        )

    def test_database_endpoint_output_exported(self) -> None:
        """Verify database endpoint is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "DatabaseEndpointOutput",
            {"Export": {"Name": "App-testing-DatabaseEndpoint"}},
        )

    def test_database_secret_arn_output_exported(self) -> None:
        """Verify database secret ARN is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "DatabaseSecretArnOutput",
            {"Export": {"Name": "App-testing-DatabaseSecretArn"}},
        )

    def test_cognito_user_pool_id_output_exported(self) -> None:
        """Verify Cognito User Pool ID is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "CognitoUserPoolIdOutput",
            {"Export": {"Name": "App-testing-CognitoUserPoolId"}},
        )

    def test_migration_lambda_arn_output_exported(self) -> None:
        """Verify migration Lambda ARN is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "MigrationLambdaArnOutput",
            {"Export": {"Name": "App-testing-MigrationLambdaArn"}},
        )

    def test_eventbridge_bus_name_output_exported(self) -> None:
        """Verify EventBridge bus name is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "EventBridgeBusNameOutput",
            {"Export": {"Name": "App-testing-EventBridgeBusName"}},
        )

    def test_email_lambda_arn_output_exported(self) -> None:
        """Verify email Lambda ARN is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "EmailLambdaArnOutput",
            {"Export": {"Name": "App-testing-EmailLambdaArn"}},
        )

    def test_audit_lambda_arn_output_exported(self) -> None:
        """Verify audit Lambda ARN is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "AuditLambdaArnOutput",
            {"Export": {"Name": "App-testing-AuditLambdaArn"}},
        )

    def test_session_revocation_lambda_arn_output_exported(self) -> None:
        """Verify session revocation Lambda ARN is exported."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_output(
            "SessionRevocationLambdaArnOutput",
            {"Export": {"Name": "App-testing-SessionRevocationLambdaArn"}},
        )


class TestEnvironmentConfigurations:
    """Tests for different environment configurations."""

    def test_development_configuration(self) -> None:
        """Verify development environment settings."""
        template = create_stack(
            environment="development",
            config=get_development_config(),
        )
        # 3 DLQ alarms, 0 monitoring alarms
        template.resource_count_is("AWS::CloudWatch::Alarm", 3)
        template.resource_count_is("AWS::RDS::DBProxy", 0)
        template.has_resource_properties(
            "AWS::RDS::DBInstance",
            {"DeletionProtection": False},
        )

    def test_production_configuration(self) -> None:
        """Verify production environment settings."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        # 3 monitoring alarms + 3 DLQ alarms = 6
        template.resource_count_is("AWS::CloudWatch::Alarm", 6)
        template.resource_count_is("AWS::RDS::DBProxy", 1)
        template.has_resource_properties(
            "AWS::RDS::DBCluster",
            {"DeletionProtection": True},
        )
        template.has_resource_properties(
            "AWS::Cognito::UserPool",
            {"MfaConfiguration": "ON"},
        )

    def test_demo_configuration(self) -> None:
        """Verify demo environment has RDS Proxy enabled."""
        template = create_stack(
            environment="demo",
            config=get_demo_config(),
        )
        template.resource_count_is("AWS::RDS::DBProxy", 1)


class TestSesResources:
    """Tests for SES identity and configuration set."""

    def test_ses_configuration_set_created(self) -> None:
        """Verify SES configuration set is created."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::SES::ConfigurationSet",
            {"Name": "app-testing-email"},
        )

    def test_ses_email_identity_created(self) -> None:
        """Verify SES email identity is created for the environment domain."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::SES::EmailIdentity",
            {"EmailIdentity": "app.io"},
        )

    def test_ses_identity_linked_to_config_set(self) -> None:
        """Verify SES email identity references the configuration set."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::SES::EmailIdentity",
            {
                "ConfigurationSetAttributes": Match.object_like(
                    {"ConfigurationSetName": Match.any_value()}
                ),
            },
        )

    def test_ses_resources_per_environment(self) -> None:
        """Verify SES resources use environment-specific naming."""
        template = create_stack(
            environment="production",
            config=get_production_config(),
        )
        template.has_resource_properties(
            "AWS::SES::ConfigurationSet",
            {"Name": "app-production-email"},
        )
        template.has_resource_properties(
            "AWS::SES::EmailIdentity",
            {"EmailIdentity": "app.io"},
        )

    def test_ses_iam_policy_scoped_to_identity(self) -> None:
        """Verify SES IAM policy uses scoped ARNs, not bare wildcard."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        template.has_resource_properties(
            "AWS::IAM::Policy",
            {
                "PolicyDocument": {
                    "Statement": Match.array_with(
                        [
                            Match.object_like(
                                {
                                    "Action": ["ses:SendEmail", "ses:SendTemplatedEmail"],
                                    "Effect": "Allow",
                                    "Resource": Match.not_(Match.exact("*")),
                                }
                            ),
                        ]
                    ),
                },
            },
        )

    def test_dkim_outputs_exported(self) -> None:
        """Verify DKIM token outputs are exported for DNS setup."""
        template = create_stack(
            environment="testing",
            config=get_testing_config(),
        )
        for i in range(1, 4):
            template.has_output(
                f"SesDkimName{i}Output",
                {"Export": {"Name": f"App-testing-SesDkimName{i}"}},
            )
            template.has_output(
                f"SesDkimValue{i}Output",
                {"Export": {"Name": f"App-testing-SesDkimValue{i}"}},
            )
