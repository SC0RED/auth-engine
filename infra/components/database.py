"""RDS PostgreSQL / Aurora Serverless v2 database construct."""

import json
from typing import Any

from aws_cdk import Duration, RemovalPolicy
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_rds as rds
from aws_cdk import aws_secretsmanager as secretsmanager
from constructs import Construct


class Database(Construct):
    """Database construct supporting standard RDS PostgreSQL or Aurora Serverless v2.

    When ``config["use_aurora"]`` is ``True``, creates an Aurora Serverless v2
    cluster.  Otherwise creates a standard RDS PostgreSQL instance.

    Both modes produce the same public interface so downstream constructs
    (Lambda, RDS Proxy, outputs) work without changes.

    Attributes:
        proxy: RDS Proxy instance (None if not enabled).
        connection_endpoint: The endpoint to use for connections (proxy or direct).
        secret: The Secrets Manager secret with database credentials.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment: str,
        vpc: ec2.IVpc,
        security_group: ec2.ISecurityGroup,
        config: dict[str, Any],
        **kwargs: Any,
    ) -> None:
        """Initialize database construct.

        Args:
            scope: CDK scope.
            construct_id: Unique identifier.
            environment: Deployment environment name.
            vpc: VPC for the database (custom VPC or default VPC).
            security_group: Security group for the database.
            config: Environment-specific configuration.
            **kwargs: Additional construct properties.
        """
        super().__init__(scope, construct_id, **kwargs)

        credentials = rds.Credentials.from_generated_secret(
            username="app_admin",
            secret_name=f"app-{environment}-db-credentials",
        )

        # Subnet selection:
        # - Aurora or custom VPC: PRIVATE_ISOLATED
        # - RDS + default VPC: PUBLIC (publicly accessible)
        if config["use_aurora"] or config["use_vpc"]:
            subnet_selection = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED)
        else:
            # Default VPC with public subnets for dev/test
            subnet_selection = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC)

        if config["use_aurora"]:
            if not config["use_vpc"]:
                error_message = "Aurora requires VPC - set use_vpc: true for Aurora deployments"
                raise ValueError(error_message)
            self._create_aurora_cluster(
                environment=environment,
                vpc=vpc,
                security_group=security_group,
                config=config,
                credentials=credentials,
                subnet_selection=subnet_selection,
            )
        else:
            self._create_rds_instance(
                environment=environment,
                vpc=vpc,
                security_group=security_group,
                config=config,
                credentials=credentials,
                subnet_selection=subnet_selection,
            )

        # RDS Proxy (production / demo)
        self.proxy: rds.DatabaseProxy | None = None
        if config["enable_rds_proxy"]:
            proxy_target = (
                rds.ProxyTarget.from_cluster(self._cluster)
                if config["use_aurora"]
                else rds.ProxyTarget.from_instance(self._instance)
            )
            self.proxy = rds.DatabaseProxy(
                self,
                "RdsProxy",
                db_proxy_name=f"app-{environment}-proxy",
                proxy_target=proxy_target,
                secrets=[self.secret],
                vpc=vpc,
                vpc_subnets=ec2.SubnetSelection(
                    subnet_type=ec2.SubnetType.PRIVATE_ISOLATED,
                ),
                security_groups=[security_group],
                require_tls=True,
            )

        # Restricted app user secret for RLS enforcement.
        # Runtime Lambdas connect as app_app (no BYPASSRLS),
        # while the admin secret is reserved for migrations.
        self.app_secret = secretsmanager.Secret(
            self,
            "AppUserSecret",
            secret_name=f"app-{environment}-db-app-credentials",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template=json.dumps({"username": "app_user"}),
                generate_string_key="password",
                exclude_punctuation=True,
                password_length=32,
            ),
        )

    def _create_aurora_cluster(
        self,
        *,
        environment: str,
        vpc: ec2.IVpc,
        security_group: ec2.ISecurityGroup,
        config: dict[str, Any],
        credentials: rds.Credentials,
        subnet_selection: ec2.SubnetSelection,
    ) -> None:
        """Create an Aurora Serverless v2 PostgreSQL cluster."""
        self._cluster = rds.DatabaseCluster(
            self,
            "AuroraCluster",
            cluster_identifier=f"app-{environment}",
            engine=rds.DatabaseClusterEngine.aurora_postgres(
                version=rds.AuroraPostgresEngineVersion.VER_16_6,
            ),
            serverless_v2_min_capacity=0.5,
            serverless_v2_max_capacity=config["aurora_max_acu"],
            writer=rds.ClusterInstance.serverless_v2(
                "Writer",
                auto_minor_version_upgrade=True,
            ),
            vpc=vpc,
            vpc_subnets=subnet_selection,
            security_groups=[security_group],
            credentials=credentials,
            default_database_name="app",
            backup=rds.BackupProps(
                retention=Duration.days(config["backup_retention_days"]),
            ),
            deletion_protection=config["deletion_protection"],
            removal_policy=(
                RemovalPolicy.RETAIN if config["deletion_protection"] else RemovalPolicy.DESTROY
            ),
            storage_encrypted=True,
        )

        cluster_secret = self._cluster.secret
        if cluster_secret is None:
            raise RuntimeError("Aurora cluster secret was not created")
        self.secret = cluster_secret

    def _create_rds_instance(
        self,
        *,
        environment: str,
        vpc: ec2.IVpc,
        security_group: ec2.ISecurityGroup,
        config: dict[str, Any],
        credentials: rds.Credentials,
        subnet_selection: ec2.SubnetSelection,
    ) -> None:
        """Create a standard RDS PostgreSQL instance.

        When use_vpc is False, creates a publicly accessible instance in default VPC.
        When use_vpc is True, creates a private instance in custom VPC.
        """
        self._instance = rds.DatabaseInstance(
            self,
            "PostgresInstance",
            instance_identifier=f"app-{environment}",
            engine=rds.DatabaseInstanceEngine.postgres(
                version=rds.PostgresEngineVersion.VER_16_6,
            ),
            instance_type=ec2.InstanceType(config["rds_instance_class"]),
            vpc=vpc,
            vpc_subnets=subnet_selection,
            security_groups=[security_group],
            credentials=credentials,
            database_name="app",
            backup_retention=Duration.days(config["backup_retention_days"]),
            deletion_protection=config["deletion_protection"],
            removal_policy=(
                RemovalPolicy.RETAIN if config["deletion_protection"] else RemovalPolicy.DESTROY
            ),
            storage_encrypted=True,
            allocated_storage=20,
            max_allocated_storage=100,
            multi_az=config["deletion_protection"],
            publicly_accessible=not config["use_vpc"],
        )

        instance_secret = self._instance.secret
        if instance_secret is None:
            raise RuntimeError("Database instance secret was not created")
        self.secret = instance_secret

    @property
    def connection_endpoint(self) -> str:
        """Get the connection endpoint (proxy if available, otherwise direct).

        Returns:
            The hostname to use for database connections.
        """
        if self.proxy:
            return self.proxy.endpoint
        if hasattr(self, "_cluster"):
            return self._cluster.cluster_endpoint.hostname
        return self._instance.db_instance_endpoint_address
