"""VPC and networking construct for App infrastructure."""

from typing import Any

from aws_cdk import aws_ec2 as ec2
from constructs import Construct


class Networking(Construct):
    """VPC with private subnets, security groups, and VPC endpoints.

    Creates a VPC with private isolated subnets (no NAT Gateway) and
    VPC endpoints for AWS service access from within the VPC.

    Attributes:
        vpc: The VPC.
        lambda_security_group: Security group for Lambda functions.
        aurora_security_group: Security group for Aurora cluster.
        vpce_security_group: Security group for VPC endpoints.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment: str,
        **kwargs: Any,
    ) -> None:
        """Initialize networking construct.

        Args:
            scope: CDK scope.
            construct_id: Unique identifier.
            environment: Deployment environment name.
            **kwargs: Additional construct properties.
        """
        super().__init__(scope, construct_id, **kwargs)

        # VPC with private isolated subnets only (no NAT, no internet)
        self.vpc = ec2.Vpc(
            self,
            "Vpc",
            vpc_name=f"app-{environment}-vpc",
            max_azs=2,
            nat_gateways=0,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="Private",
                    subnet_type=ec2.SubnetType.PRIVATE_ISOLATED,
                    cidr_mask=24,
                ),
            ],
        )

        # Security group for Lambda functions
        self.lambda_security_group = ec2.SecurityGroup(
            self,
            "LambdaSecurityGroup",
            vpc=self.vpc,
            security_group_name=f"app-{environment}-lambda-sg",
            description="Security group for Lambda functions",
            allow_all_outbound=False,
        )

        # Security group for Aurora cluster
        self.aurora_security_group = ec2.SecurityGroup(
            self,
            "AuroraSecurityGroup",
            vpc=self.vpc,
            security_group_name=f"app-{environment}-aurora-sg",
            description="Security group for Aurora PostgreSQL",
            allow_all_outbound=False,
        )

        # Security group for VPC endpoints
        self.vpce_security_group = ec2.SecurityGroup(
            self,
            "VpceSecurityGroup",
            vpc=self.vpc,
            security_group_name=f"app-{environment}-vpce-sg",
            description="Security group for VPC endpoints",
            allow_all_outbound=False,
        )

        # Lambda -> Aurora on port 5432
        self.aurora_security_group.add_ingress_rule(
            peer=self.lambda_security_group,
            connection=ec2.Port.tcp(5432),
            description="Allow Lambda to connect to Aurora",
        )

        # Lambda -> VPC endpoints on port 443
        self.vpce_security_group.add_ingress_rule(
            peer=self.lambda_security_group,
            connection=ec2.Port.tcp(443),
            description="Allow Lambda to access VPC endpoints",
        )

        # Lambda outbound to Aurora
        self.lambda_security_group.add_egress_rule(
            peer=self.aurora_security_group,
            connection=ec2.Port.tcp(5432),
            description="Allow Lambda outbound to Aurora",
        )

        # Lambda outbound to VPC endpoints
        self.lambda_security_group.add_egress_rule(
            peer=self.vpce_security_group,
            connection=ec2.Port.tcp(443),
            description="Allow Lambda outbound to VPC endpoints",
        )

        # VPC Interface Endpoint: Secrets Manager (for reading DB credentials)
        self.vpc.add_interface_endpoint(
            "SecretsManagerEndpoint",
            service=ec2.InterfaceVpcEndpointAwsService.SECRETS_MANAGER,
            security_groups=[self.vpce_security_group],
            subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED),
        )

        # VPC Interface Endpoint: EventBridge (for Lambda -> events:PutEvents)
        self.vpc.add_interface_endpoint(
            "EventBridgeEndpoint",
            service=ec2.InterfaceVpcEndpointAwsService.EVENTBRIDGE,
            security_groups=[self.vpce_security_group],
            subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED),
        )

        # VPC Interface Endpoint: SES (for Email Lambda -> SES)
        self.vpc.add_interface_endpoint(
            "SesEndpoint",
            service=ec2.InterfaceVpcEndpointAwsService.SES,
            security_groups=[self.vpce_security_group],
            subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED),
        )

        # VPC Interface Endpoint: Cognito IDP (for API Lambda -> Cognito Admin APIs)
        self.vpc.add_interface_endpoint(
            "CognitoIdpEndpoint",
            service=ec2.InterfaceVpcEndpointAwsService("cognito-idp"),
            security_groups=[self.vpce_security_group],
            subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED),
        )

        # VPC Gateway Endpoint: S3 (free)
        self.vpc.add_gateway_endpoint(
            "S3Endpoint",
            service=ec2.GatewayVpcEndpointAwsService.S3,
            subnets=[ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED)],
        )
