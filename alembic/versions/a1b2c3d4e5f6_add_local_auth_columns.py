"""Add local auth provider columns to users table.

Revision ID: a1b2c3d4e5f6
Revises: 0e191f3c2e8e
Create Date: 2026-04-17

Adds password_hash and mfa_secret columns for local auth mode (AUTH_PROVIDER=local).
Both nullable — only populated when running without Cognito.
"""

from alembic import op
import sqlalchemy as sa

revision = "a1b2c3d4e5f6"
down_revision = "0e191f3c2e8e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("mfa_secret", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "mfa_secret")
    op.drop_column("users", "password_hash")
