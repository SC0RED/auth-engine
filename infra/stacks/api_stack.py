"""API stack definition with Aurora PostgreSQL, Cognito, Lambda, and EventBridge."""

from typing import Any

from aws_cdk import CfnOutput, Stack
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_ssm as ssm
from constructs import Construct
from infra.components.auth import Authentication
from infra.components.compute import Compute
from infra.components.database import Database
from infra.components.events import EventBus
from infra.components.listeners import Listeners
from infra.components.networking import Networking


class ApiStack(Stack):
    """Main API stack with VPC, Aurora, Cognito, Lambda, and API Gateway."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        environment: str,
        config: dict[str, Any],
        **kwargs: Any,  # CDK stacks require Any for kwargs
    ) -> None:
        """Initialize the API stack.

        Args:
            scope: CDK scope.
            construct_id: Unique identifier for this stack.
            environment: Deployment environment (development, testing, demo, production).
            config: Environment-specific configuration.
            **kwargs: Additional stack properties.
        """
        super().__init__(scope, construct_id, **kwargs)

        self._environment = environment
        self._config = config

        # Lambda Layer: Python dependencies from backend-layer repo
        layer_arn = ssm.StringParameter.value_for_string_parameter(
            self,
            f"/app/{environment}/backend-layer-arn",
        )
        backend_layer = lambda_.LayerVersion.from_layer_version_arn(
            self,
            "BackendLayer",
            layer_version_arn=layer_arn,
        )

        # Networking: VPC, subnets, security groups, VPC endpoints
        # If use_vpc is True: create full custom VPC with private isolated subnets,
        #                     NAT Gateways, and VPC endpoints (production-grade)
        # If use_vpc is False: create minimal public VPC for dev/test environments
        #                     (publicly accessible RDS, no NAT costs)
        if config["use_vpc"]:
            networking = Networking(
                self,
                "Networking",
                environment=environment,
            )
            vpc = networking.vpc
            database_security_group = networking.aurora_security_group
            lambda_security_group = networking.lambda_security_group
        else:
            # Create minimal VPC with only public subnets (no NAT Gateway costs)
            vpc = ec2.Vpc(
                self,
                "PublicVpc",
                vpc_name=f"app-{environment}-public",
                max_azs=2,
                nat_gateways=0,  # No NAT Gateway (cost savings for dev/test)
                subnet_configuration=[
                    ec2.SubnetConfiguration(
                        name="Public",
                        subnet_type=ec2.SubnetType.PUBLIC,
                        cidr_mask=24,
                    )
                ],
            )

            # Create security group for publicly accessible RDS
            database_security_group = ec2.SecurityGroup(
                self,
                "PublicDatabaseSecurityGroup",
                vpc=vpc,
                description=f"Security group for publicly accessible RDS in {environment}",
                allow_all_outbound=True,
            )
            database_security_group.add_ingress_rule(
                peer=ec2.Peer.any_ipv4(),
                connection=ec2.Port.tcp(5432),
                description="Allow PostgreSQL access from anywhere",
            )

            # Create security group for Lambda functions (not used since Lambda won't be in VPC)
            lambda_security_group = ec2.SecurityGroup(
                self,
                "PublicLambdaSecurityGroup",
                vpc=vpc,
                description=f"Security group for Lambda functions in {environment}",
                allow_all_outbound=True,
            )

        # Database: RDS PostgreSQL or Aurora Serverless v2
        database = Database(
            self,
            "Database",
            environment=environment,
            vpc=vpc,
            security_group=database_security_group,
            config=config,
        )

        # Authentication: Cognito User Pool
        authentication = Authentication(
            self,
            "Auth",
            environment=environment,
            config=config,
        )

        # EventBridge: Custom event bus
        event_bus_construct = EventBus(
            self,
            "Events",
            environment=environment,
        )

        # Compute: Lambda functions and API Gateway
        compute = Compute(
            self,
            "Compute",
            environment=environment,
            vpc=vpc,
            lambda_security_group=lambda_security_group,
            database_secret_arn=database.secret.secret_arn,
            app_database_secret_arn=database.app_secret.secret_arn,
            database_endpoint=database.connection_endpoint,
            user_pool=authentication.user_pool,
            config=config,
            backend_layer=backend_layer,
            event_bus_name=event_bus_construct.event_bus.event_bus_name,
            cognito_app_client_id=authentication.app_client.user_pool_client_id,
        )

        # Listeners: Event-driven Lambda functions
        listeners = Listeners(
            self,
            "Listeners",
            environment=environment,
            event_bus=event_bus_construct.event_bus,
            database_secret_arn=database.secret.secret_arn,
            app_database_secret_arn=database.app_secret.secret_arn,
            database_endpoint=database.connection_endpoint,
            config=config,
            vpc=vpc,
            lambda_security_group=lambda_security_group,
            backend_layer=backend_layer,
            user_pool=authentication.user_pool,
        )

        # CloudWatch Alarms (if monitoring is enabled)
        if config["enable_monitoring"]:
            cloudwatch.Alarm(
                self,
                "LambdaErrorAlarm",
                metric=compute.api_handler.metric_errors(),
                threshold=5,
                evaluation_periods=1,
                alarm_description=f"Lambda function errors for {environment}",
            )

            cloudwatch.Alarm(
                self,
                "ApiGateway4xxAlarm",
                metric=compute.api.metric_client_error(),
                threshold=10,
                evaluation_periods=2,
                alarm_description=f"API Gateway 4xx errors for {environment}",
            )

            cloudwatch.Alarm(
                self,
                "ApiGateway5xxAlarm",
                metric=compute.api.metric_server_error(),
                threshold=5,
                evaluation_periods=1,
                alarm_description=f"API Gateway 5xx errors for {environment}",
            )

        # Outputs
        CfnOutput(
            self,
            "ApiEndpointOutput",
            value=compute.api.url,
            description=f"API Gateway endpoint for {environment}",
            export_name=f"App-{environment}-ApiEndpoint",
        )

        CfnOutput(
            self,
            "LambdaArnOutput",
            value=compute.api_handler.function_arn,
            description=f"Lambda function ARN for {environment}",
            export_name=f"App-{environment}-LambdaArn",
        )

        CfnOutput(
            self,
            "DatabaseEndpointOutput",
            value=database.connection_endpoint,
            description=f"Database endpoint for {environment}",
            export_name=f"App-{environment}-DatabaseEndpoint",
        )

        CfnOutput(
            self,
            "DatabaseSecretArnOutput",
            value=database.secret.secret_arn,
            description=f"Database credentials secret ARN for {environment}",
            export_name=f"App-{environment}-DatabaseSecretArn",
        )

        CfnOutput(
            self,
            "CognitoUserPoolIdOutput",
            value=authentication.user_pool.user_pool_id,
            description=f"Cognito User Pool ID for {environment}",
            export_name=f"App-{environment}-CognitoUserPoolId",
        )

        CfnOutput(
            self,
            "CognitoAppClientIdOutput",
            value=authentication.app_client.user_pool_client_id,
            description=f"Cognito App Client ID for {environment}",
            export_name=f"App-{environment}-CognitoAppClientId",
        )

        CfnOutput(
            self,
            "MigrationLambdaArnOutput",
            value=compute.migration_handler.function_arn,
            description=f"Migration Lambda ARN for {environment}",
            export_name=f"App-{environment}-MigrationLambdaArn",
        )

        CfnOutput(
            self,
            "EventBridgeBusNameOutput",
            value=event_bus_construct.event_bus.event_bus_name,
            description=f"EventBridge bus name for {environment}",
            export_name=f"App-{environment}-EventBridgeBusName",
        )

        for i in range(1, 4):
            name = getattr(listeners.ses_identity, f"dkim_dns_token_name{i}")
            value = getattr(listeners.ses_identity, f"dkim_dns_token_value{i}")
            CfnOutput(
                self,
                f"SesDkimName{i}Output",
                value=name,
                description=f"SES DKIM CNAME name {i} for {environment}.app.io",
                export_name=f"App-{environment}-SesDkimName{i}",
            )
            CfnOutput(
                self,
                f"SesDkimValue{i}Output",
                value=value,
                description=f"SES DKIM CNAME value {i} for {environment}.app.io",
                export_name=f"App-{environment}-SesDkimValue{i}",
            )

        CfnOutput(
            self,
            "EmailLambdaArnOutput",
            value=listeners.email_handler.function_arn,
            description=f"Email Lambda ARN for {environment}",
            export_name=f"App-{environment}-EmailLambdaArn",
        )

        CfnOutput(
            self,
            "AuditLambdaArnOutput",
            value=listeners.audit_handler.function_arn,
            description=f"Audit Lambda ARN for {environment}",
            export_name=f"App-{environment}-AuditLambdaArn",
        )

        CfnOutput(
            self,
            "SessionRevocationLambdaArnOutput",
            value=listeners.session_revocation_handler.function_arn,
            description=f"Session Revocation Lambda ARN for {environment}",
            export_name=f"App-{environment}-SessionRevocationLambdaArn",
        )
