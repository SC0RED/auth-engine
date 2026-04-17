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

## Local Development

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (Python package manager)
- Docker (for local PostgreSQL)

### 1. Install dependencies

```bash
uv sync --dev
```

### 2. Start PostgreSQL

```bash
docker compose up -d
```

This starts a PostgreSQL 16 instance at `localhost:5432` with:
- Database: `app`
- User: `app`
- Password: `app`

### 3. Run database migrations

```bash
make migrate
```

### 4. Set environment variables

For **local development without AWS** (recommended for getting started):

```bash
export AUTH_PROVIDER=local
export DATABASE_HOST=localhost
export DATABASE_PORT=5432
export DATABASE_NAME=app
export DATABASE_USER=app
export DATABASE_PASSWORD=app
export JWT_SECRET_KEY=local-dev-secret
export ENVIRONMENT=development
```

For **Cognito mode** (production-like setup):

```bash
export AUTH_PROVIDER=cognito
export DATABASE_HOST=localhost
export DATABASE_PORT=5432
export DATABASE_NAME=app
export DATABASE_USER=app
export DATABASE_PASSWORD=app
export COGNITO_USER_POOL_ID=your-pool-id
export COGNITO_APP_CLIENT_ID=your-client-id
export AWS_REGION=us-east-1
export ENVIRONMENT=development
```

### 5. Start the dev server

```bash
make dev
```

The API is now running at **http://localhost:8000** with hot reload.

- Swagger UI: http://localhost:8000/docs
- OpenAPI spec: http://localhost:8000/openapi.json
- Health check: http://localhost:8000/health

### 6. Onboard a tenant (create first admin user)

```bash
curl -X POST http://localhost:8000/internal/v1/onboard \
  -H "Content-Type: application/json" \
  -d '{
    "organization_name": "Demo Org",
    "admin_username": "admin",
    "admin_email": "admin@example.com",
    "admin_name": "Admin User",
    "facility_name": "HQ",
    "facility_type": "office",
    "address_line_1": "123 Main St",
    "city": "New York",
    "state_province": "NY",
    "postal_code": "10001",
    "country": "US"
  }'
```

This creates:
- An organization
- A facility
- Default roles (TENANT_ADMIN + VIEWER)
- An admin user with a temporary password
- The admin must change their password on first login

In local mode, the temporary password is auto-generated and hashed in the database. Check the server logs for the generated password.

### 7. Test login

```bash
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin@example.com", "password": "temp-password"}'
```

## Auth Provider Modes

| Mode | `AUTH_PROVIDER` | AWS Needed | Use Case |
|------|----------------|------------|----------|
| **Local** | `local` | No | Local dev, testing, CI, demos |
| **Cognito** | `cognito` | Yes | Staging, production |

### Local Mode (`AUTH_PROVIDER=local`)

- Passwords stored as bcrypt hashes in the `users.password_hash` column
- JWTs generated locally using `JWT_SECRET_KEY`
- TOTP MFA via pyotp (stored in `users.mfa_secret`)
- Password reset codes stored in memory (reset on server restart)
- No AWS credentials or services required
- Fully offline — works without internet

### Cognito Mode (`AUTH_PROVIDER=cognito`)

- Authentication delegated to AWS Cognito user pools
- Tokens issued by Cognito, validated by API Gateway authorizer
- MFA managed by Cognito (TOTP + SMS)
- Password policies enforced by Cognito
- Requires `COGNITO_USER_POOL_ID` and `COGNITO_APP_CLIENT_ID`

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
