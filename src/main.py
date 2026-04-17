"""FastAPI application entry point.

This module provides the FastAPI application with Mangum adapter for
AWS Lambda deployment. The app includes structured logging middleware
and database connectivity via Aurora PostgreSQL.

Run locally with: make dev
Deployed to Lambda via: Mangum adapter
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mangum import Mangum
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.config import get_settings
from src.core.middleware.route_isolation import RouteIsolationMiddleware
from src.core.middleware.tenant_context import TenantContextMiddleware
from src.database.engine import create_database_engine, create_session_factory
from src.exceptions import AppError
from src.exceptions.handlers import convert_integrity_error
from src.health import HealthStatus, create_health_response
from src.logging import get_logger, setup_logging
from src.logging.adapters.asgi_adapter import LoggingMiddleware
from src.user_management.api.auth.router import router as auth_router
from src.user_management.api.internal.facilities import router as internal_facility_router
from src.user_management.api.internal.onboarding import router as onboarding_router
from src.user_management.api.internal.organizations import (
    router as internal_org_router,
)
from src.user_management.api.internal.roles import router as internal_role_router
from src.user_management.api.internal.screens import router as internal_screen_router
from src.user_management.api.internal.tenant_data import (
    router as internal_tenant_data_router,
)
from src.user_management.api.internal.users import router as internal_user_router
from src.user_management.api.tenant.facilities import (
    router as tenant_facility_router,
)
from src.user_management.api.tenant.organizations import (
    router as tenant_org_router,
)
from src.user_management.api.tenant.roles import router as tenant_role_router
from src.user_management.api.tenant.screens import router as tenant_screen_router
from src.user_management.api.tenant.users import router as tenant_user_router

# Configure logging once at startup
setup_logging()

logger = get_logger(__name__)


@asynccontextmanager
async def handle_lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Manage application lifecycle events.

    Creates the database engine on startup and disposes it on shutdown.

    Args:
        application: The FastAPI application instance.
    """
    settings = get_settings()

    engine = create_database_engine(settings)
    session_factory = create_session_factory(engine)
    application.state.database_engine = engine
    application.state.session_factory = session_factory

    logger.info("Application started", extra={"environment": settings.environment.value})

    yield

    await engine.dispose()
    logger.info("Application shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="Application API",
    description="Multi-tenant backend platform",
    version="0.1.0",
    lifespan=handle_lifespan,
)

# Add middleware in correct order (last added = first executed)
# Execution order: logging → tenant context → route isolation → endpoint
app.add_middleware(RouteIsolationMiddleware)
app.add_middleware(TenantContextMiddleware)
app.add_middleware(LoggingMiddleware)


@app.exception_handler(AppError)
async def handle_app_error(
    _request: Request,
    error: AppError,
) -> JSONResponse:
    """Convert AppError to proper HTTP response."""
    return JSONResponse(
        status_code=error.http_status,
        content={
            "error": {
                "code": error.error_code,
                "message": error.message,
            },
            "meta": {},
        },
    )


@app.exception_handler(IntegrityError)
async def handle_integrity_error(
    _request: Request,
    error: IntegrityError,
) -> JSONResponse:
    """Convert database IntegrityError to proper HTTP response via constraint registry."""
    mapped = convert_integrity_error(error)
    return JSONResponse(
        status_code=mapped.http_status,
        content={
            "error": {
                "code": mapped.error_code,
                "message": mapped.message,
            },
            "meta": {},
        },
    )


# Auth routers (no prefix - router already has /auth)
app.include_router(auth_router)

# Tenant routers
app.include_router(tenant_org_router, prefix="/api/v1")
app.include_router(tenant_facility_router, prefix="/api/v1")
app.include_router(tenant_user_router, prefix="/api/v1")
app.include_router(tenant_role_router, prefix="/api/v1")
app.include_router(tenant_screen_router, prefix="/api/v1")

# Internal routers
app.include_router(internal_org_router, prefix="/internal/v1")
app.include_router(internal_facility_router, prefix="/internal/v1")
app.include_router(onboarding_router, prefix="/internal/v1")
app.include_router(internal_user_router, prefix="/internal/v1")
app.include_router(internal_role_router, prefix="/internal/v1")
app.include_router(internal_screen_router, prefix="/internal/v1")
app.include_router(internal_tenant_data_router, prefix="/internal/v1")
# Lambda handler via Mangum
handler = Mangum(app)


@app.get("/")
async def get_root() -> dict[str, str]:
    """Get root endpoint."""
    logger.info("Root endpoint called")
    return {"status": "ok", "message": "API is running"}


@app.get("/health")
async def get_health() -> dict[str, object]:
    """Get health check status including database connectivity."""
    database_status = HealthStatus.HEALTHY
    try:
        engine = app.state.database_engine
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError):
        database_status = HealthStatus.UNHEALTHY

    return create_health_response(
        checks={"database": database_status},
        version="0.1.0",
    )
