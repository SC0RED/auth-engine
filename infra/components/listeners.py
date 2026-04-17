"""Listener Lambda functions with EventBridge rules, DLQs, and alarms."""

from typing import Any, cast

from aws_cdk import Duration, Stack
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_ses as ses
from aws_cdk import aws_sqs as sqs
from constructs import Construct


class Listeners(Construct):
    """Event-driven listener Lambdas for email, audit, and session revocation.

    Creates 3 Lambda functions triggered by EventBridge rules, each with
    its own SQS dead-letter queue and CloudWatch alarm for DLQ depth.

    Attributes:
        email_handler: The email listener Lambda function.
        audit_handler: The audit listener Lambda function.
        session_revocation_handler: The session revocation listener Lambda function.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment: str,
        event_bus: events.IEventBus,
        database_secret_arn: str,
        app_database_secret_arn: str,
        database_endpoint: str,
        config: dict[str, Any],
        vpc: ec2.IVpc,
        lambda_security_group: ec2.ISecurityGroup,
        backend_layer: lambda_.ILayerVersion,
        user_pool: cognito.IUserPool,
        **kwargs: Any,
    ) -> None:
        """Initialize listeners construct.

        Args:
            scope: CDK scope.
            construct_id: Unique identifier.
            environment: Deployment environment name.
            event_bus: EventBridge bus for event rules.
            database_secret_arn: ARN of the admin database credentials secret.
            app_database_secret_arn: ARN of the restricted app user secret.
            database_endpoint: Database connection endpoint hostname.
            config: Environment-specific configuration.
            vpc: VPC for Lambda placement (custom VPC or default VPC).
            lambda_security_group: Security group for Lambda functions.
            backend_layer: Lambda layer with Python dependencies.
            user_pool: Cognito User Pool for session revocation.
            **kwargs: Additional construct properties.
        """
        super().__init__(scope, construct_id, **kwargs)

        asset_excludes = [
            ".venv",
            "venv",
            ".git",
            ".github",
            ".idea",
            ".vscode",
            "__pycache__",
            "*.pyc",
            "cdk.out",
            "node_modules",
            "tests",
            "infra_tests",
            "infra",
            ".pytest_cache",
            ".coverage",
            "coverage.xml",
            ".ruff_cache",
            ".claude",
            ".scannerwork",
        ]

        vpc_config: dict[str, Any] = {}
        if config["use_vpc"]:
            vpc_config = {
                "vpc": vpc,
                "vpc_subnets": ec2.SubnetSelection(
                    subnet_type=ec2.SubnetType.PRIVATE_ISOLATED,
                ),
                "security_groups": [lambda_security_group],
            }

        # --- SES Identity & Configuration Set ---
        ses_domain = "app.io"

        email_config_set = ses.ConfigurationSet(
            self,
            "EmailConfigSet",
            configuration_set_name=f"app-{environment}-email",
        )

        self.ses_identity = ses.EmailIdentity(
            self,
            "EmailIdentity",
            identity=ses.Identity.domain(ses_domain),
            configuration_set=email_config_set,
        )

        # --- Email Listener ---
        email_dlq = sqs.Queue(
            self,
            "EmailDlq",
            queue_name=f"app-{environment}-email-dlq",
        )

        self.email_handler = lambda_.Function(
            self,
            "EmailHandler",
            function_name=f"app-{environment}-email",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="src.listeners.email.handler.handler",
            code=lambda_.Code.from_asset("..", exclude=asset_excludes),
            timeout=Duration.seconds(60),
            memory_size=256,
            layers=[backend_layer],
            environment={
                "ENVIRONMENT": environment,
                "SERVICE_NAME": "app-email",
                "EVENTBRIDGE_BUS_NAME": event_bus.event_bus_name,
                "SES_FROM_ADDRESS": f"noreply@{ses_domain}",
                "SES_REGION": "us-east-1",
                "SES_CONFIGURATION_SET": email_config_set.configuration_set_name,
                "LOG_LEVEL": "INFO",
            },
            log_retention=logs.RetentionDays(config["log_retention_days"]),
            **vpc_config,
        )

        email_dlq_target = targets.LambdaFunction(
            cast("lambda_.IFunction", self.email_handler),
            dead_letter_queue=email_dlq,
            max_event_age=Duration.hours(24),
            retry_attempts=3,
        )

        events.Rule(
            self,
            "EmailRule",
            rule_name=f"app-{environment}-email-rule",
            event_bus=event_bus,
            event_pattern=events.EventPattern(
                source=["app"],
                detail_type=[
                    "TenantOnboarded",
                    "UserInvited",
                    "PasswordResetRequested",
                    "UserDeactivated",
                    "TenantSuspended",
                    "TenantChurned",
                    "PasswordChanged",
                ],
            ),
            targets=[cast("events.IRuleTarget", email_dlq_target)],
        )

        # Email Lambda: SES + EventBridge permissions
        ses_account_prefix = f"arn:aws:ses:{Stack.of(self).region}:{Stack.of(self).account}"
        self.email_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ses:SendEmail", "ses:SendTemplatedEmail"],
                resources=[
                    f"{ses_account_prefix}:identity/*",
                    f"{ses_account_prefix}:configuration-set/{email_config_set.configuration_set_name}",
                ],
            )
        )
        self.email_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["events:PutEvents"],
                resources=[event_bus.event_bus_arn],
            )
        )

        cloudwatch.Alarm(
            self,
            "EmailDlqAlarm",
            metric=email_dlq.metric_approximate_number_of_messages_visible(
                period=Duration.minutes(15),
            ),
            threshold=0,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            evaluation_periods=1,
            datapoints_to_alarm=1,
            alarm_description=f"Email DLQ has messages for {environment}",
        )

        # --- Audit Listener ---
        audit_dlq = sqs.Queue(
            self,
            "AuditDlq",
            queue_name=f"app-{environment}-audit-dlq",
        )

        self.audit_handler = lambda_.Function(
            self,
            "AuditHandler",
            function_name=f"app-{environment}-audit",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="src.listeners.audit.handler.handler",
            code=lambda_.Code.from_asset("..", exclude=asset_excludes),
            timeout=Duration.seconds(30),
            memory_size=256,
            layers=[backend_layer],
            environment={
                "ENVIRONMENT": environment,
                "SERVICE_NAME": "app-audit",
                "DATABASE_SECRET_ARN": app_database_secret_arn,
                "DATABASE_HOST": database_endpoint,
                "DATABASE_NAME": "app",
                "DATABASE_PORT": "5432",
                "LOG_LEVEL": "INFO",
            },
            log_retention=logs.RetentionDays(config["log_retention_days"]),
            **vpc_config,
        )

        audit_dlq_target = targets.LambdaFunction(
            cast("lambda_.IFunction", self.audit_handler),
            dead_letter_queue=audit_dlq,
            max_event_age=Duration.hours(24),
            retry_attempts=3,
        )

        events.Rule(
            self,
            "AuditRule",
            rule_name=f"app-{environment}-audit-rule",
            event_bus=event_bus,
            event_pattern=events.EventPattern(
                source=["app"],
            ),
            targets=[cast("events.IRuleTarget", audit_dlq_target)],
        )

        # Audit Lambda: Secrets Manager permissions
        self.audit_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["secretsmanager:GetSecretValue"],
                resources=[app_database_secret_arn],
            )
        )

        cloudwatch.Alarm(
            self,
            "AuditDlqAlarm",
            metric=audit_dlq.metric_approximate_number_of_messages_visible(
                period=Duration.minutes(5),
            ),
            threshold=0,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            evaluation_periods=1,
            datapoints_to_alarm=1,
            alarm_description=f"Audit DLQ has messages for {environment} (critical)",
        )

        # --- Session Revocation Listener ---
        session_revocation_dlq = sqs.Queue(
            self,
            "SessionRevocationDlq",
            queue_name=f"app-{environment}-session-revocation-dlq",
        )

        self.session_revocation_handler = lambda_.Function(
            self,
            "SessionRevocationHandler",
            function_name=f"app-{environment}-session-revocation",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="src.listeners.session_revocation.handler.handler",
            code=lambda_.Code.from_asset("..", exclude=asset_excludes),
            timeout=Duration.seconds(30),
            memory_size=256,
            layers=[backend_layer],
            environment={
                "ENVIRONMENT": environment,
                "SERVICE_NAME": "app-session-revocation",
                "DATABASE_SECRET_ARN": app_database_secret_arn,
                "DATABASE_HOST": database_endpoint,
                "DATABASE_NAME": "app",
                "DATABASE_PORT": "5432",
                "COGNITO_USER_POOL_ID": user_pool.user_pool_id,
                "LOG_LEVEL": "INFO",
            },
            log_retention=logs.RetentionDays(config["log_retention_days"]),
            **vpc_config,
        )

        session_revocation_dlq_target = targets.LambdaFunction(
            cast("lambda_.IFunction", self.session_revocation_handler),
            dead_letter_queue=session_revocation_dlq,
            max_event_age=Duration.hours(24),
            retry_attempts=3,
        )

        events.Rule(
            self,
            "SessionRevocationRule",
            rule_name=f"app-{environment}-session-revocation-rule",
            event_bus=event_bus,
            event_pattern=events.EventPattern(
                source=["app"],
                detail_type=[
                    "UserDeactivated",
                    "TenantSuspended",
                    "TenantChurned",
                    "UserLogout",
                ],
            ),
            targets=[cast("events.IRuleTarget", session_revocation_dlq_target)],
        )

        # Session Revocation Lambda: Secrets Manager permissions
        self.session_revocation_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["secretsmanager:GetSecretValue"],
                resources=[app_database_secret_arn],
            )
        )

        # Session Revocation Lambda: Cognito permissions for global sign-out
        self.session_revocation_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["cognito-idp:AdminUserGlobalSignOut"],
                resources=[user_pool.user_pool_arn],
            )
        )

        cloudwatch.Alarm(
            self,
            "SessionRevocationDlqAlarm",
            metric=session_revocation_dlq.metric_approximate_number_of_messages_visible(
                period=Duration.minutes(5),
            ),
            threshold=0,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            evaluation_periods=1,
            datapoints_to_alarm=1,
            alarm_description=f"Session Revocation DLQ has messages for {environment} (critical)",
        )
