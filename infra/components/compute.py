"""Lambda and API Gateway compute construct."""

from typing import Any, cast

from aws_cdk import Duration
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct


class Compute(Construct):
    """Lambda functions and API Gateway for the App API.

    Creates the API Lambda (with Mangum/FastAPI), a migration Lambda
    for Alembic operations, and an API Gateway with Cognito authorization.

    Attributes:
        api_handler: The main API Lambda function.
        migration_handler: The migration Lambda function.
        api: The API Gateway REST API.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment: str,
        vpc: ec2.IVpc,
        lambda_security_group: ec2.ISecurityGroup,
        database_secret_arn: str,
        app_database_secret_arn: str,
        database_endpoint: str,
        user_pool: cognito.IUserPool,
        config: dict[str, Any],
        backend_layer: lambda_.ILayerVersion,
        event_bus_name: str,
        cognito_app_client_id: str,
        **kwargs: Any,
    ) -> None:
        """Initialize compute construct.

        Args:
            scope: CDK scope.
            construct_id: Unique identifier.
            environment: Deployment environment name.
            vpc: VPC for Lambda placement (custom VPC or default VPC).
            lambda_security_group: Security group for Lambda functions.
            database_secret_arn: ARN of the admin database credentials secret.
            app_database_secret_arn: ARN of the restricted app user secret.
            database_endpoint: Database connection endpoint hostname.
            user_pool: Cognito User Pool for API authorization.
            config: Environment-specific configuration.
            backend_layer: Lambda layer with Python dependencies.
            event_bus_name: EventBridge bus name for publishing events.
            cognito_app_client_id: Cognito app client ID.
            **kwargs: Additional construct properties.
        """
        super().__init__(scope, construct_id, **kwargs)

        # Exclude non-runtime files from Lambda asset to avoid copying .venv (~235MB)
        # per synth, which exhausts disk space in CI with multiple test synthesizations.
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

        # API Lambda uses the restricted app user (no BYPASSRLS)
        api_lambda_environment = {
            "ENVIRONMENT": environment,
            "SERVICE_NAME": "app-api",
            "DATABASE_SECRET_ARN": app_database_secret_arn,
            "DATABASE_HOST": database_endpoint,
            "DATABASE_NAME": "app",
            "DATABASE_PORT": "5432",
            "COGNITO_USER_POOL_ID": user_pool.user_pool_id,
            "COGNITO_APP_CLIENT_ID": cognito_app_client_id,
            "EVENTBRIDGE_BUS_NAME": event_bus_name,
            "ENABLE_MONITORING": str(config["enable_monitoring"]),
            "GEOCODE_PLACE_INDEX_NAME": f"app-{environment}-place-index",
            "LOG_LEVEL": "INFO",
        }

        # Migration Lambda uses admin secret + knows about app secret for provisioning
        migration_lambda_environment = {
            "ENVIRONMENT": environment,
            "SERVICE_NAME": "app-api",
            "DATABASE_SECRET_ARN": database_secret_arn,
            "APP_DATABASE_SECRET_ARN": app_database_secret_arn,
            "DATABASE_HOST": database_endpoint,
            "DATABASE_NAME": "app",
            "DATABASE_PORT": "5432",
            "COGNITO_USER_POOL_ID": user_pool.user_pool_id,
            "COGNITO_APP_CLIENT_ID": cognito_app_client_id,
            "EVENTBRIDGE_BUS_NAME": event_bus_name,
            "ENABLE_MONITORING": str(config["enable_monitoring"]),
            "LOG_LEVEL": "INFO",
        }

        # Build VPC configuration conditionally
        # If use_vpc is False, don't attach Lambda to VPC (allows internet access without NAT)
        vpc_config: dict[str, Any] = {}
        if config["use_vpc"]:
            vpc_config = {
                "vpc": vpc,
                "vpc_subnets": ec2.SubnetSelection(
                    subnet_type=ec2.SubnetType.PRIVATE_ISOLATED,
                ),
                "security_groups": [lambda_security_group],
            }

        # API Lambda
        self.api_handler = lambda_.Function(
            self,
            "ApiHandler",
            function_name=f"app-{environment}-api",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="src.main.handler",
            code=lambda_.Code.from_asset("..", exclude=asset_excludes),
            timeout=Duration.seconds(30),
            memory_size=512,
            layers=[backend_layer],
            environment=api_lambda_environment,
            log_retention=logs.RetentionDays(config["log_retention_days"]),
            **vpc_config,
        )

        # Migration Lambda
        self.migration_handler = lambda_.Function(
            self,
            "MigrationHandler",
            function_name=f"app-{environment}-migration",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="src.database.migration_handler.handle_migration",
            code=lambda_.Code.from_asset("..", exclude=asset_excludes),
            timeout=Duration.seconds(300),
            memory_size=512,
            layers=[backend_layer],
            environment=migration_lambda_environment,
            log_retention=logs.RetentionDays(config["log_retention_days"]),
            **vpc_config,
        )

        # API Lambda: read the restricted app user secret
        self.api_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["secretsmanager:GetSecretValue"],
                resources=[app_database_secret_arn],
            )
        )

        # Migration Lambda: read both admin and app user secrets
        self.migration_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["secretsmanager:GetSecretValue"],
                resources=[database_secret_arn, app_database_secret_arn],
            )
        )

        # API Lambda: EventBridge permissions
        self.api_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["events:PutEvents"],
                resources=[
                    f"arn:aws:events:*:*:event-bus/app-{environment}-event-bus",
                ],
            )
        )

        # API Lambda: Cognito Admin permissions
        self.api_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "cognito-idp:AdminCreateUser",
                    "cognito-idp:AdminSetUserPassword",
                    "cognito-idp:AdminGetUser",
                    "cognito-idp:AdminUpdateUserAttributes",
                    "cognito-idp:AdminDisableUser",
                    "cognito-idp:AdminEnableUser",
                    "cognito-idp:AdminInitiateAuth",
                    "cognito-idp:AdminRespondToAuthChallenge",
                ],
                resources=[user_pool.user_pool_arn],
            )
        )

        # API Lambda: AWS Location Service permissions (geocoding)
        self.api_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["geo:SearchPlaceIndexForText"],
                resources=[
                    f"arn:aws:geo:*:*:place-index/app-{environment}-place-index",
                ],
            )
        )

        # Cognito Authorizer
        authorizer = apigw.CognitoUserPoolsAuthorizer(
            self,
            "CognitoAuthorizer",
            authorizer_name=f"app-{environment}-authorizer",
            cognito_user_pools=[user_pool],
        )

        # API Gateway
        self.api = apigw.RestApi(
            self,
            "ApiEndpoint",
            rest_api_name=f"app-{environment}-api",
            description=f"App API - {environment}",
            deploy_options=apigw.StageOptions(
                stage_name=environment,
                logging_level=(
                    apigw.MethodLoggingLevel.INFO
                    if config["enable_monitoring"]
                    else apigw.MethodLoggingLevel.OFF
                ),
                metrics_enabled=config["enable_monitoring"],
                tracing_enabled=config["enable_monitoring"],
            ),
            default_method_options=apigw.MethodOptions(
                authorizer=authorizer,
                authorization_type=apigw.AuthorizationType.COGNITO,
            ),
        )

        lambda_integration = apigw.LambdaIntegration(
            cast("lambda_.IFunction", self.api_handler),
        )

        # Health endpoint - no authentication required
        health_resource = self.api.root.add_resource("health")
        health_resource.add_method(
            "GET",
            lambda_integration,
            authorization_type=apigw.AuthorizationType.NONE,
        )

        # Auth endpoints - no authentication required (login, refresh, etc.)
        authentication_resource = self.api.root.add_resource("auth")
        authentication_proxy = authentication_resource.add_resource("{proxy+}")
        authentication_proxy.add_method(
            "ANY",
            lambda_integration,
            authorization_type=apigw.AuthorizationType.NONE,
        )

        # Root endpoint - requires authentication
        self.api.root.add_method("GET", lambda_integration)

        # Proxy for all other routes - requires authentication (inherited default)
        self.api.root.add_proxy(
            default_integration=lambda_integration,
            any_method=True,
        )
