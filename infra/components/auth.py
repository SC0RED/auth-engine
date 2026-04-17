"""Cognito authentication construct for API Gateway authorization."""

from typing import Any

from aws_cdk import Duration, RemovalPolicy
from aws_cdk import aws_cognito as cognito
from constructs import Construct


class Authentication(Construct):
    """Cognito User Pool and App Client for API authentication.

    Creates a Cognito User Pool with environment-specific settings
    for password policy, MFA, and token expiration.

    Attributes:
        user_pool: The Cognito User Pool.
        app_client: The User Pool App Client.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment: str,
        config: dict[str, Any],
        **kwargs: Any,
    ) -> None:
        """Initialize authentication construct.

        Args:
            scope: CDK scope.
            construct_id: Unique identifier.
            environment: Deployment environment name.
            config: Environment-specific configuration.
            **kwargs: Additional construct properties.
        """
        super().__init__(scope, construct_id, **kwargs)

        self.user_pool = cognito.UserPool(
            self,
            "UserPool",
            user_pool_name=f"app-{environment}",
            self_sign_up_enabled=config["cognito_self_signup"],
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            password_policy=cognito.PasswordPolicy(
                min_length=12 if config["cognito_strict_password"] else 8,
                require_lowercase=True,
                require_uppercase=True,
                require_digits=True,
                require_symbols=config["cognito_strict_password"],
            ),
            mfa=(cognito.Mfa.REQUIRED if config["cognito_mfa_required"] else cognito.Mfa.OPTIONAL),
            mfa_second_factor=cognito.MfaSecondFactor(sms=False, otp=True),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            removal_policy=(
                RemovalPolicy.RETAIN if config["deletion_protection"] else RemovalPolicy.DESTROY
            ),
        )

        self.app_client = self.user_pool.add_client(
            "AppClient",
            user_pool_client_name=f"app-{environment}-client",
            auth_flows=cognito.AuthFlow(
                user_password=True,
                user_srp=True,
            ),
            access_token_validity=Duration.minutes(
                config["cognito_access_token_minutes"],
            ),
            refresh_token_validity=Duration.days(
                config["cognito_refresh_token_days"],
            ),
            prevent_user_existence_errors=True,
        )
