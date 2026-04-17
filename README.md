# auth-engine

A plug-and-play, multi-tenant authentication module built on FastAPI, AWS Cognito, and PostgreSQL with row-level security.

## Capabilities

- **Native authentication** — username/email + password login, token refresh, logout
- **Password management** — change, reset, first-login forced change
- **MFA** — TOTP and SMS setup and verification
- **Invitation flow** — token-based user invitation with account activation
- **SSO** — SAML/OIDC authorization redirect (callback ready for implementation)
- **Multi-tenancy** — row-level security, tenant context middleware, route isolation
- **RBAC** — role-based permissions with per-screen action granularity
- **Audit logging** — event-driven audit trail via EventBridge
- **Domain events** — 22 typed events with listeners for audit, email, and session revocation

## Tech Stack

- **Framework:** FastAPI + Pydantic 2.0
- **Database:** PostgreSQL (Aurora Serverless v2) + SQLAlchemy 2.0 + Alembic
- **Auth:** AWS Cognito (user pools, MFA, SSO)
- **Runtime:** AWS Lambda via Mangum adapter
- **Infrastructure:** AWS CDK (Python)
- **Events:** Amazon EventBridge

## Local Development — Zero AWS Required

The fastest way to try this out. Runs fully offline using bcrypt passwords, locally-signed JWTs, and TOTP MFA. No Cognito, no EventBridge, no AWS credentials.

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Docker

### Quickstart — One Command

```bash
uv sync --dev
make bootstrap
make dev-local
```

That's it. `make bootstrap` does:

1. Starts PostgreSQL 16 via `docker compose` on port **5433** (avoids conflict with local PostgreSQL on 5432)
2. Runs Alembic migrations
3. Seeds an internal admin user

After bootstrap completes, `make dev-local` starts the API at **http://localhost:8100** with hot reload.

**Default admin credentials** (printed by the seed script):

```
email:    admin@local.dev
username: admin
password: admin123!
```

### Verify it's running

```bash
# Health check
curl http://localhost:8100/

# Login
curl -X POST http://localhost:8100/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin@local.dev", "password": "admin123!"}'
```

### Swagger UI & OpenAPI

- Swagger UI: http://localhost:8100/docs
- OpenAPI spec: http://localhost:8100/openapi.json

### Onboard a tenant

Using the admin token from login:

```bash
TOKEN=$(curl -s -X POST http://localhost:8100/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin@local.dev","password":"admin123!"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['access_token'])")

# First, pick an organization_type_id (the DB seeds 7 types — hospital, vendor, etc.)
curl -s http://localhost:8100/internal/v1/organization-types \
  -H "Authorization: Bearer $TOKEN"

# Then onboard
curl -X POST http://localhost:8100/internal/v1/onboard \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "organization_name": "Demo Org",
    "organization_type_id": "<id-from-above>",
    "tenant_type": "healthcare",
    "subscription_tier": "professional",
    "admin_username": "demo-admin",
    "admin_email": "admin@demo.dev",
    "admin_name": "Demo Admin",
    "facility_name": "HQ",
    "facility_type": "office",
    "address_line_1": "123 Main St",
    "city": "New York",
    "state_province": "NY",
    "postal_code": "10001"
  }'
```

Or use the [`auth-mcp`](../auth-mcp) server to do it through Claude/Cursor in natural language.

### Useful Make targets

| Command | What it does |
|---------|--------------|
| `make bootstrap` | Full setup: Docker DB + migrations + seed admin |
| `make dev-local` | Start API server on port 8100 with `AUTH_PROVIDER=local` |
| `make db-up` | Start PostgreSQL only |
| `make db-down` | Stop PostgreSQL |
| `make db-migrate` | Run migrations |
| `make db-seed` | Seed the internal admin user |
| `make db-reset` | Drop and recreate DB with fresh migrations |
| `make test` | Run unit tests (1347 tests) |

## Cognito Mode — For AWS Deployment

To run with real Cognito (production-like setup), set these env vars and start with `make dev`:

```bash
export AUTH_PROVIDER=cognito
export DATABASE_URL=postgresql+asyncpg://app:app@localhost:5433/app
export COGNITO_USER_POOL_ID=your-pool-id
export COGNITO_APP_CLIENT_ID=your-client-id
export AWS_REGION=us-east-1
export ENVIRONMENT=development

make dev
```

See the [AWS deployment section](#aws-deployment) for the full Cognito + Lambda + API Gateway stack.

## Auth Provider Modes

| Mode | `AUTH_PROVIDER` | AWS Needed | Use Case |
|------|----------------|------------|----------|
| **Local** | `local` | No | Local dev, demos, CI, offline work |
| **Cognito** | `cognito` | Yes | Staging, production |

### Local Mode (`AUTH_PROVIDER=local`)

- Passwords stored as bcrypt hashes in the `users.password_hash` column
- JWTs generated locally using `JWT_SECRET_KEY`
- TOTP MFA via `pyotp` (stored in `users.mfa_secret`)
- Password reset codes stored in memory (reset on server restart)
- Domain events logged instead of published to EventBridge
- No AWS credentials or services required

### Cognito Mode (`AUTH_PROVIDER=cognito`)

- Authentication delegated to AWS Cognito user pools
- Tokens issued by Cognito, validated by API Gateway authorizer
- MFA managed by Cognito (TOTP + SMS)
- Password policies enforced by Cognito
- Events published to EventBridge

## Using with auth-mcp (MCP Server)

The companion [auth-mcp](../auth-mcp) server connects AI tools to this API:

```bash
# Start auth-engine first
make dev

# Then in the auth-mcp directory
APP_API_URL=http://localhost:8000 \
APP_USERNAME=admin@example.com \
APP_PASSWORD=your-password \
uv run auth-mcp
```

See the [auth-mcp README](../auth-mcp/README.md) for MCP client configuration.

## Running Tests

```bash
# Unit tests (fast, no external dependencies)
make test

# Just unit tests without coverage
uv run python -m pytest tests/unit/ -q --no-cov
```

## API Endpoints

### Auth (`/auth/*`) — Public
| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/login` | Login with username/email + password |
| POST | `/auth/refresh` | Refresh access token |
| POST | `/auth/logout` | Logout and revoke refresh token |
| POST | `/auth/password/change` | Change password |
| POST | `/auth/password/change-first-login` | Set new password on first login |
| POST | `/auth/password/reset-request` | Request password reset code |
| POST | `/auth/password/reset` | Reset password with code |
| POST | `/auth/invitation/accept/{token}` | Accept invitation and set password |
| POST | `/auth/mfa/setup` | Set up TOTP or SMS MFA |
| POST | `/auth/mfa/verify` | Verify MFA code to complete login |
| GET | `/auth/sso/authorize` | Get SSO redirect URL |
| POST | `/auth/sso/callback` | SSO callback handler |

### Tenant (`/api/v1/*`) — Authenticated, RLS-scoped
| Resource | Endpoints |
|----------|-----------|
| Organizations | GET/PATCH `/organizations/me`, GET/PATCH `/organizations/me/management-config` |
| Users | GET/POST `/users`, GET/PATCH/DELETE `/users/{id}`, POST `/users/invite`, GET/PATCH `/users/me` |
| Roles | GET/POST `/roles`, GET/PATCH/DELETE `/roles/{id}` |
| Facilities | GET/POST `/facilities`, GET/PATCH `/facilities/{id}`, POST `/facilities/{id}/deactivate` |
| Screens | GET `/screens`, GET `/screens/{code}` |

### Internal (`/internal/v1/*`) — Admin-only, cross-tenant
Full CRUD for organizations, users, roles, facilities, screens, plus tenant onboarding and audit logs.

## Project Structure

```
src/
├── auth/              JWT extraction, user claims model
├── core/              Database, middleware, events, schemas
├── exceptions/        Exception hierarchy (AppError base)
├── user_management/   Models, services, API routes, events
├── listeners/         Audit, email, session revocation handlers
├── logging/           Structured logging
├── observability/     CloudWatch metrics
├── config.py          Pydantic settings
├── constants.py       Platform constants
└── main.py            FastAPI app entry point

infra/                 AWS CDK infrastructure
tests/                 Unit + E2E tests (95%+ coverage target)
alembic/               Database migrations
openspec/              API specifications
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_HOST` | PostgreSQL host | `localhost` |
| `DATABASE_PORT` | PostgreSQL port | `5432` |
| `DATABASE_NAME` | Database name | `app` |
| `DATABASE_USER` | Database user | `app_user` |
| `DATABASE_PASSWORD` | Database password | — |
| `COGNITO_USER_POOL_ID` | AWS Cognito user pool ID | — |
| `COGNITO_APP_CLIENT_ID` | Cognito app client ID | — |
| `AWS_REGION` | AWS region | `us-east-1` |
| `ENVIRONMENT` | Deployment environment | `development` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `EVENTBRIDGE_BUS_NAME` | EventBridge bus name | `app-events` |
| `SES_FROM_ADDRESS` | Email sender address | `noreply@example.com` |
