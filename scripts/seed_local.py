"""Seed script for local development.

Creates an internal admin user directly in the database so you can
authenticate and use the API without Cognito.

Usage:
    # From `make db-seed` (preferred — uses docker-compose defaults)
    make db-seed

    # Or manually, matching the docker-compose config in this repo:
    DATABASE_URL="postgresql+asyncpg://app:app@localhost:5433/app" \
    uv run python scripts/seed_local.py

Environment variables (all optional):
    SEED_ADMIN_EMAIL    — default: admin@local.dev
    SEED_ADMIN_USERNAME — default: admin
    SEED_ADMIN_PASSWORD — default: admin123!
    SEED_ADMIN_NAME     — default: Local Admin
"""

import asyncio
import os
import sys
from uuid import uuid4

import bcrypt
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.user_management.models.user import User  # noqa: E402


ADMIN_EMAIL = os.environ.get("SEED_ADMIN_EMAIL", "admin@local.dev")
ADMIN_USERNAME = os.environ.get("SEED_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("SEED_ADMIN_PASSWORD", "admin123!")
ADMIN_NAME = os.environ.get("SEED_ADMIN_NAME", "Local Admin")


async def seed() -> None:
    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://app:app@localhost:5433/app",
    )

    engine = create_async_engine(database_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Check if admin already exists
        result = await session.execute(
            select(User).where(User.email == ADMIN_EMAIL)
        )
        existing = result.scalars().first()
        if existing:
            print(f"Admin user already exists: {ADMIN_EMAIL}")
            print(f"  user_id: {existing.id}")
            print(f"  is_internal: {existing.is_internal}")
            await engine.dispose()
            return

        # Create internal admin user
        password_hash = bcrypt.hashpw(ADMIN_PASSWORD.encode(), bcrypt.gensalt()).decode()

        admin = User(
            id=uuid4(),
            username=ADMIN_USERNAME,
            email=ADMIN_EMAIL,
            name=ADMIN_NAME,
            cognito_sub=str(uuid4()),  # Local placeholder
            authentication_provider="native",
            status="active",
            is_active=True,
            is_internal=True,
            force_password_change=False,
            password_hash=password_hash,
        )
        session.add(admin)
        await session.commit()

        print("Internal admin user created:")
        print(f"  email:    {ADMIN_EMAIL}")
        print(f"  username: {ADMIN_USERNAME}")
        print(f"  password: {ADMIN_PASSWORD}")
        print(f"  user_id:  {admin.id}")
        print(f"  internal: True")
        print()
        print("You can now login:")
        print(f'  curl -X POST http://localhost:8100/auth/login \\')
        print(f'    -H "Content-Type: application/json" \\')
        print(f'    -d \'{{"username": "{ADMIN_EMAIL}", "password": "{ADMIN_PASSWORD}"}}\'')

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
