"""create user management schema

Revision ID: 4e989b71ed20
Revises:
Create Date: 2026-02-20 17:19:00.000000+00:00

This migration creates the complete User Management schema with:
- Organization hierarchy with ltree paths
- User authentication and authorization tables
- Role-based access control with permissions
- Facilities management
- Audit logging
- Row-Level Security (RLS) policies for multi-tenancy
- Seed data (organization types, screens, super admin role)
- Unique constraints for data integrity
"""

import os
from collections.abc import Sequence
from uuid import NAMESPACE_DNS, uuid4, uuid5

import boto3
import sqlalchemy as sa
import sqlalchemy_utils
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "4e989b71ed20"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create all User Management tables, seed data, and constraints."""
    # Enable PostgreSQL extensions
    op.execute("CREATE EXTENSION IF NOT EXISTS ltree")

    _create_tables()
    _create_rls_policies()
    _create_additional_constraints()
    _seed_organization_types()
    _seed_screens()
    _seed_super_admin_role()


def _create_tables() -> None:
    """Create all User Management tables."""
    # Create organization_types table
    op.create_table(
        "organization_types",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("name"),
    )

    # Create screens table
    op.create_table(
        "screens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("module", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    # Create organizations table with ltree path
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("organization_type_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_type", sa.String(length=50), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("path", sqlalchemy_utils.types.ltree.LtreeType(), nullable=False),
        sa.Column("depth", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("allow_platform_admin_access", sa.Boolean(), nullable=False),
        sa.Column("can_manage_child_roles", sa.Boolean(), nullable=True),
        sa.Column("can_manage_child_users", sa.Boolean(), nullable=True),
        sa.Column("can_view_child_dashboard", sa.Boolean(), nullable=True),
        sa.Column("can_receive_child_alerts", sa.Boolean(), nullable=True),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("subscription_tier", sa.String(length=50), nullable=False),
        sa.Column("contract_start", sa.Date(), nullable=True),
        sa.Column("contract_end", sa.Date(), nullable=True),
        sa.Column("billing_contact_email", sa.String(length=255), nullable=True),
        sa.Column("primary_contact_email", sa.String(length=255), nullable=False),
        sa.Column("onboarded_by", sa.Uuid(), nullable=True),
        sa.Column("onboarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_type_id"],
            ["organization_types.id"],
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    # Note: onboarded_by FK to users will be added after users table is created

    # Create organization_relationships table
    op.create_table(
        "organization_relationships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("related_organization_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["related_organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "related_organization_id",
            "relationship_type",
            name="uq_org_relationships_pair_type",
        ),
    )

    # Create roles table
    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),  # Nullable for system roles
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_system_role", sa.Boolean(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    # Note: created_by FK to users will be added after users table is created

    # Create users table
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),  # Nullable for internal users
        sa.Column("role_id", sa.Uuid(), nullable=True),  # Nullable for internal users
        sa.Column("username", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("cognito_sub", sa.String(length=255), nullable=False),
        sa.Column("authentication_provider", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("facility_access", sa.ARRAY(sa.String()), nullable=True),
        sa.Column(
            "notification_preferences",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), nullable=False),
        sa.Column("force_password_change", sa.Boolean(), nullable=False),
        sa.Column("invitation_token", sa.Text(), nullable=True),
        sa.Column("invitation_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_default_admin", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cognito_sub"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("username"),
    )

    # Add foreign keys that depend on users table
    op.create_foreign_key(
        "fk_organizations_onboarded_by",
        "organizations",
        "users",
        ["onboarded_by"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_roles_created_by",
        "roles",
        "users",
        ["created_by"],
        ["id"],
    )

    # Create facilities table
    op.create_table(
        "facilities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("facility_type", sa.String(length=100), nullable=False),
        sa.Column("address_line_1", sa.String(length=255), nullable=False),
        sa.Column("address_line_2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("county", sa.String(length=100), nullable=True),
        sa.Column("state_province", sa.String(length=100), nullable=False),
        sa.Column("postal_code", sa.String(length=20), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("is_geocoded", sa.Boolean(), nullable=False),
        sa.Column("timezone", sa.String(length=50), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("emitter_settings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    # Create role_permissions table
    op.create_table(
        "role_permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("screen_id", sa.Uuid(), nullable=False),
        sa.Column("can_view", sa.Boolean(), nullable=False),
        sa.Column("can_create", sa.Boolean(), nullable=False),
        sa.Column("can_edit", sa.Boolean(), nullable=False),
        sa.Column("can_delete", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["screen_id"],
            ["screens.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "role_id",
            "screen_id",
            name="uq_role_permissions_role_screen",
        ),
    )

    # Create audit_log table
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column("actor_type", sa.String(length=50), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_label", sa.String(length=255), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=100), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=True),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=500), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def _create_rls_policies() -> None:
    """Enable Row-Level Security on tenant-scoped tables.

    FORCE ensures RLS applies even to table owner (needed for tests).
    """
    op.execute("ALTER TABLE organizations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE organizations FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE facilities ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE facilities FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE role_permissions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")

    op.execute("""
        CREATE POLICY tenant_isolation_policy ON organizations
        FOR ALL
        USING (
            id = current_setting('app.current_tenant_id', true)::uuid
            OR current_setting('app.is_internal', true)::boolean = true
        )
    """)

    op.execute("""
        CREATE POLICY tenant_isolation_policy ON roles
        FOR ALL
        USING (
            organization_id = current_setting('app.current_tenant_id', true)::uuid
            OR current_setting('app.is_internal', true)::boolean = true
            OR organization_id IS NULL  -- System roles visible to all
        )
    """)

    op.execute("""
        CREATE POLICY tenant_isolation_policy ON users
        FOR ALL
        USING (
            organization_id = current_setting('app.current_tenant_id', true)::uuid
            OR current_setting('app.is_internal', true)::boolean = true
        )
    """)

    op.execute("""
        CREATE POLICY tenant_isolation_policy ON facilities
        FOR ALL
        USING (
            organization_id = current_setting('app.current_tenant_id', true)::uuid
            OR current_setting('app.is_internal', true)::boolean = true
        )
    """)

    op.execute("""
        CREATE POLICY tenant_isolation_policy ON role_permissions
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM roles
                WHERE roles.id = role_permissions.role_id
                AND (
                    roles.organization_id = current_setting('app.current_tenant_id', true)::uuid
                    OR current_setting('app.is_internal', true)::boolean = true
                    OR roles.organization_id IS NULL  -- System roles
                )
            )
        )
    """)


def _create_additional_constraints() -> None:
    """Create partial unique indexes that cannot be defined in create_table."""
    op.execute(
        "CREATE UNIQUE INDEX uq_roles_org_name_active"
        " ON roles (organization_id, name)"
        " WHERE is_active = true"
    )


def _seed_organization_types() -> None:
    """Seed 7 organization types per design doc Section 2.4."""
    organization_types = [
        ("hospital", "Hospital"),
        ("vendor", "Vendor"),
        ("pharmacy", "Pharmacy"),
        ("utility", "Utility"),
        ("education", "Education"),
        ("public_health", "Public Health"),
        ("emergency_management", "Emergency Management"),
    ]
    for code, name in organization_types:
        type_id = str(uuid5(NAMESPACE_DNS, code))
        op.execute(
            sa.text(
                "INSERT INTO organization_types (id, code, name, is_active)"
                " VALUES (CAST(:id AS uuid), :code, :name, true)"
            ).bindparams(id=type_id, code=code, name=name)
        )


def _seed_screens() -> None:
    """Seed 7 screen definitions per design doc Section 2.4."""
    screens = [
        ("tenant_roles", "Roles", "Administration", False, 1),
        ("tenant_users", "Users", "Administration", False, 2),
        ("tenant_facilities", "Facilities", "Administration", False, 3),
        ("tenant_organization_profile", "Organization Profile", "Settings", False, 4),
        ("internal_roles", "Roles", "Platform Administration", True, 1),
        ("internal_users", "Users", "Platform Administration", True, 2),
        ("internal_organizations", "Organizations", "Platform Administration", True, 3),
    ]
    for code, name, module, is_internal, display_order in screens:
        screen_id = str(uuid5(NAMESPACE_DNS, code))
        op.execute(
            sa.text(
                "INSERT INTO screens (id, code, name, module, is_internal, is_active, display_order)"
                " VALUES (CAST(:id AS uuid), :code, :name, :module, :is_internal, true, :display_order)"
            ).bindparams(
                id=screen_id,
                code=code,
                name=name,
                module=module,
                is_internal=is_internal,
                display_order=display_order,
            )
        )


def _seed_super_admin_role() -> None:
    """Seed Platform Super Admin role with full permissions on internal screens."""
    role_id = str(uuid4())
    op.execute(
        sa.text(
            "INSERT INTO roles"
            " (id, name, description, organization_id, is_system_role,"
            " is_internal, status, is_active, created_by)"
            " VALUES (CAST(:id AS uuid), 'Platform Super Admin',"
            " 'Full access to all platform administration functions',"
            " NULL, true, true, 'active', true, NULL)"
        ).bindparams(id=role_id)
    )

    connection = op.get_bind()
    internal_screens = connection.execute(
        sa.text("SELECT id FROM screens WHERE is_internal = true")
    ).fetchall()

    for screen_row in internal_screens:
        permission_id = str(uuid4())
        op.execute(
            sa.text(
                "INSERT INTO role_permissions"
                " (id, role_id, screen_id, can_view, can_create, can_edit, can_delete)"
                " VALUES (CAST(:id AS uuid), CAST(:role_id AS uuid), CAST(:screen_id AS uuid), true, true, true, true)"
            ).bindparams(
                id=permission_id,
                role_id=role_id,
                screen_id=str(screen_row[0]),
            )
        )

    # Create initial admin user via Cognito (only during deployment)
    cognito_user_pool_id = os.getenv("COGNITO_USER_POOL_ID")
    initial_admin_email = os.getenv("INITIAL_ADMIN_EMAIL")
    initial_admin_password = os.getenv("INITIAL_ADMIN_PASSWORD")

    if cognito_user_pool_id and initial_admin_email and initial_admin_password:
        _create_cognito_admin_user(
            role_id=role_id,
            cognito_user_pool_id=cognito_user_pool_id,
            admin_email=initial_admin_email,
            admin_password=initial_admin_password,
        )


def _create_cognito_admin_user(
    *,
    role_id: str,
    cognito_user_pool_id: str,
    admin_email: str,
    admin_password: str,
) -> None:
    """Create the initial admin user in Cognito and PostgreSQL."""
    aws_region = os.getenv("AWS_REGION", "us-east-1")
    cognito_client = boto3.client("cognito-idp", region_name=aws_region)

    try:
        cognito_response = cognito_client.admin_create_user(
            UserPoolId=cognito_user_pool_id,
            Username=admin_email,
            UserAttributes=[
                {"Name": "email", "Value": admin_email},
                {"Name": "email_verified", "Value": "true"},
            ],
            TemporaryPassword=admin_password,
            MessageAction="SUPPRESS",
        )
        cognito_sub = cognito_response["User"]["Username"]
    except cognito_client.exceptions.UsernameExistsException:
        cognito_user = cognito_client.admin_get_user(
            UserPoolId=cognito_user_pool_id,
            Username=admin_email,
        )
        cognito_sub = next(
            attr["Value"] for attr in cognito_user["UserAttributes"] if attr["Name"] == "sub"
        )

    user_id = str(uuid4())
    op.execute(
        sa.text(
            "INSERT INTO users"
            " (id, username, email, cognito_sub, authentication_provider, name, title,"
            " organization_id, role_id, facility_access, notification_preferences,"
            " status, is_active, is_internal, force_password_change, is_default_admin)"
            " VALUES (CAST(:id AS uuid), :email, :email, :cognito_sub, 'native',"
            " 'Platform Super Admin', 'System Administrator',"
            " NULL, CAST(:role_id AS uuid), ARRAY[]::text[], '{}'::jsonb,"
            " 'active', true, true, true, false)"
        ).bindparams(
            id=user_id,
            email=admin_email,
            cognito_sub=cognito_sub,
            role_id=role_id,
        )
    )


def downgrade() -> None:
    """Drop all User Management tables, seed data, and constraints."""
    # Drop RLS policies before dropping tables
    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON role_permissions")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON facilities")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON users")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON roles")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON organizations")

    # Drop partial unique index
    op.execute("DROP INDEX IF EXISTS uq_roles_org_name_active")

    # Drop tables in reverse dependency order
    op.drop_table("audit_log")
    op.drop_table("role_permissions")
    op.drop_table("facilities")
    op.drop_table("users")
    op.drop_table("roles")
    op.drop_table("organization_relationships")
    op.drop_table("organizations")
    op.drop_table("screens")
    op.drop_table("organization_types")

    # Drop extensions
    op.execute("DROP EXTENSION IF EXISTS ltree")
