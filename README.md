<p align="center">
  <img src="docs/banner.svg" alt="auth-engine — plug-and-play multi-tenant auth" width="100%"/>
</p>

# auth-engine

A plug-and-play, multi-tenant authentication and user management backend.

**What it gives you:** Login, password management, MFA, SSO (ready), invitations, RBAC, audit logging, and multi-tenancy with row-level security. Ships as either a local Python app (for development) or an AWS Lambda + API Gateway + Cognito stack (for production).

**What makes it "plug-and-play":** A single `AUTH_PROVIDER` flag switches between a fully-local mode (bcrypt passwords, local JWTs, no cloud dependency) and a Cognito-backed mode. Same API surface in both.

```
┌──────────────────────────────────────────────────────────────┐
│                                                              │
│   Clients  ──►  auth-engine API  ──►  PostgreSQL             │
│                     │                                        │
│                     ├─► AUTH_PROVIDER=local   (bcrypt+JWT)   │
│                     └─► AUTH_PROVIDER=cognito (AWS Cognito)  │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

## Capabilities

| Feature | Description |
|---------|-------------|
| **Native authentication** | Username/email + password login, token refresh, logout |
| **Password management** | Change, reset with code, first-login forced change |
| **MFA** | TOTP and SMS setup and verification |
| **Invitation flow** | Token-based user invitation with account activation |
| **SSO** | SAML/OIDC authorization redirect (callback stub ready for implementation) |
| **Multi-tenancy** | Row-level security, tenant context middleware, route isolation |
| **RBAC** | Role-based permissions with per-screen action granularity (view/create/edit/delete) |
| **Audit logging** | Event-driven audit trail (logged locally or via EventBridge) |
| **Domain events** | 22 typed events with listeners for audit, email, session revocation |

## Tech Stack

- **Framework:** FastAPI 0.111+ with Pydantic 2.0
- **Database:** PostgreSQL 16 + SQLAlchemy 2.0 + Alembic
- **Auth (cloud mode):** AWS Cognito user pools
- **Runtime (cloud mode):** AWS Lambda via Mangum adapter
- **Infrastructure:** AWS CDK (Python)
- **Events (cloud mode):** Amazon EventBridge

---

## Local Development — Zero AWS Required

Run the full auth system on your laptop with no cloud dependencies. Passwords are hashed with bcrypt and stored in PostgreSQL; JWTs are signed locally; MFA uses `pyotp`.

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) — Python package manager
- Docker (for local PostgreSQL)

### Quickstart

```bash
# Clone and enter the repo
git clone https://github.com/SC0RED/auth-engine.git
cd auth-engine

# Install dependencies
uv sync --dev

# One-shot setup: Docker DB + migrations + seed admin user
make bootstrap

# Start the dev server on port 8100
make dev-local
```

`make bootstrap` does the following (idempotent — safe to re-run):

1. Starts PostgreSQL 16 via `docker compose` on port **5433** (avoids conflict with a host PostgreSQL on 5432)
2. Waits until the DB is healthy
3. Runs Alembic migrations
4. Seeds an internal admin user

### Default admin credentials

Printed by the seed script:

```
email:    admin@local.dev
username: admin
password: admin123!
```

> ⚠️ These credentials are for local development only. Change `SEED_ADMIN_PASSWORD` in your environment or edit `scripts/seed_local.py` for anything beyond a demo.

### Verify it's running

```bash
# Health check
curl http://localhost:8100/
# → {"status":"ok","message":"API is running"}

# Login
curl -X POST http://localhost:8100/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin@local.dev", "password": "admin123!"}'
```

### Swagger UI & OpenAPI

- Swagger UI: http://localhost:8100/docs
- OpenAPI spec: http://localhost:8100/openapi.json

### Onboard a tenant (via curl)

```bash
# 1. Get an admin token
TOKEN=$(curl -s -X POST http://localhost:8100/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin@local.dev","password":"admin123!"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['access_token'])")

# 2. Onboard (organization_type_id is seeded by migrations — see "Seeded org types" below)
curl -X POST http://localhost:8100/internal/v1/onboarding \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "organization_name": "Demo Org",
    "organization_type_id": "cffa30e3-4229-5a62-b0ad-e5bd069301e4",
    "tenant_type": "healthcare",
    "subscription_tier": "professional",
    "admin_username": "demo-admin",
    "admin_email": "admin@demo.example",
    "admin_name": "Demo Admin",
    "facility_name": "HQ",
    "facility_type": "office",
    "address_line_1": "123 Main St",
    "city": "New York",
    "state_province": "NY",
    "postal_code": "10001"
  }'
```

Or use [**auth-mcp**](https://github.com/SC0RED/auth-mcp) to do it via natural language in Claude/Cursor.

### Seeded organization types

Migrations seed 7 organization types. Their UUIDs are deterministic (generated from the code):

| Type | UUID |
|------|------|
| Hospital | `cffa30e3-4229-5a62-b0ad-e5bd069301e4` |
| Vendor | `562d9aac-d4cf-5676-8d9d-45076db8ecee` |
| Pharmacy | `da2aefb5-db83-5a83-903a-41ac0ecbdf2c` |
| Utility | `4116cb37-4d47-5b01-b7ae-5b2ab7a21c75` |
| Education | `2e535fb2-5070-516d-a313-9458f2023165` |
| Public Health | `617ae6a9-8636-5649-9f30-71fd8bdeb3c5` |
| Emergency Management | `e6e5872f-7916-539e-a35d-5edc4539e614` |

### Useful Make targets

| Command | What it does |
|---------|--------------|
| `make bootstrap` | Full local setup: Docker DB + migrations + seed admin |
| `make dev-local` | Start API on port 8100 with `AUTH_PROVIDER=local` |
| `make dev` | Start API on port 8000 with whatever env vars are set |
| `make db-up` | Start PostgreSQL only |
| `make db-down` | Stop PostgreSQL |
| `make db-migrate` | Run migrations against local DB |
| `make db-seed` | Seed the internal admin user |
| `make db-reset` | Drop and recreate DB with fresh migrations |
| `make test` | Run unit tests (1347 tests) |

---

## Using with auth-mcp

The companion [**auth-mcp**](https://github.com/SC0RED/auth-mcp) server exposes this API as MCP tools for AI assistants (Claude Desktop, Cursor, Claude Code).

Once auth-engine is running:

```bash
cd /path/to/auth-mcp
cat > .env <<EOF
APP_API_URL=http://localhost:8100
APP_USERNAME=admin@local.dev
APP_PASSWORD=admin123!
EOF

uv run auth-mcp
```

Then add auth-mcp to your AI tool's MCP config. See the [auth-mcp README](https://github.com/SC0RED/auth-mcp#readme) for details.

---

## AWS Deployment (Cognito Mode)

For production-like testing with real Cognito, Lambda, and API Gateway:

### Prerequisites

- AWS CLI configured with a profile that has deploy permissions
- [AWS CDK CLI](https://docs.aws.amazon.com/cdk/v2/guide/getting_started.html) (`npm install -g aws-cdk`)
- An S3 bucket for Lambda layer artifacts (auto-created on first deploy)

### Deploy steps

```bash
# 1. Build and publish the Lambda layer (one-time, amd64 wheels via Docker)
mkdir -p /tmp/auth-layer/python
docker run --rm -v /tmp/auth-layer/python:/out --platform linux/x86_64 \
  python:3.12-slim pip install --target /out \
  fastapi mangum sqlalchemy asyncpg "psycopg[binary]" alembic \
  pydantic pydantic-settings email-validator bcrypt PyJWT pyotp pytz \
  sqlalchemy_utils greenlet dnspython

cd /tmp/auth-layer && zip -r9 /tmp/auth-layer.zip python/

aws s3 cp /tmp/auth-layer.zip s3://<your-layer-bucket>/auth-layer.zip
LAYER_ARN=$(aws lambda publish-layer-version \
  --layer-name app-development-backend-layer \
  --compatible-runtimes python3.12 --compatible-architectures x86_64 \
  --content S3Bucket=<your-layer-bucket>,S3Key=auth-layer.zip \
  --query 'LayerVersionArn' --output text)

aws ssm put-parameter --name "/app/development/backend-layer-arn" \
  --value "$LAYER_ARN" --type String --overwrite

# 2. Deploy the CDK stack
cd infra
uv run cdk deploy App-development --require-approval never

# 3. Run migrations via the migration Lambda
aws lambda invoke --function-name app-development-migration \
  /tmp/out.json && cat /tmp/out.json
```

### Provision an internal admin in AWS

In AWS mode, users must exist in both Cognito AND the PostgreSQL database. The onboarding endpoint handles tenant admins, but for an initial internal admin you need to seed both sides:

```bash
# Create the Cognito user
SUB=$(aws cognito-idp admin-create-user \
  --user-pool-id <pool-id> \
  --username "admin@your-domain.dev" \
  --user-attributes Name=email,Value=admin@your-domain.dev Name=email_verified,Value=true \
  --temporary-password "TempPass123!" --message-action SUPPRESS \
  --query 'User.Attributes[?Name==`sub`].Value' --output text)

# Set a permanent password
aws cognito-idp admin-set-user-password \
  --user-pool-id <pool-id> \
  --username "admin@your-domain.dev" \
  --password "AdminPass123!" --permanent

# Insert into the DB (connect via your DB credentials)
psql -h <rds-endpoint> -U app_admin -d app -c "
INSERT INTO users (id, username, email, name, cognito_sub, authentication_provider,
                   status, is_active, is_internal, force_password_change, is_default_admin,
                   created_at, updated_at)
VALUES (gen_random_uuid(), 'admin', 'admin@your-domain.dev', 'Admin',
        '$SUB', 'native', 'active', true, true, false, false, now(), now());
"
```

### Environment config overview

| Deployment environment | DB | VPC | Cognito MFA |
|------------------------|-----|-----|-------------|
| `development` | RDS t4g.micro | Public (no NAT) | Optional |
| `testing` | RDS t4g.micro | Public (no NAT) | Optional |
| `demo` | Aurora Serverless v2 (2 ACU) | Private + NAT | Optional |
| `production` | Aurora Serverless v2 (8 ACU) | Private + NAT | Required |

### Approximate AWS cost

For the `development` environment, the monthly cost is **~$15** (RDS t4g.micro + Secrets Manager + minimal Lambda/API Gateway usage). No NAT Gateway in dev keeps it cheap.

---

## Auth Provider Modes

| Mode | `AUTH_PROVIDER` | AWS Needed | Use Case |
|------|----------------|------------|----------|
| **Local** | `local` | No | Local dev, demos, CI, offline work |
| **Cognito** | `cognito` | Yes | Staging, production |

### Local mode details

- Passwords stored as bcrypt hashes in `users.password_hash`
- JWTs generated locally using `JWT_SECRET_KEY` (HS256)
- TOTP MFA via `pyotp` (secret stored in `users.mfa_secret`)
- Password reset codes held in memory (reset on server restart)
- Domain events logged to stdout instead of EventBridge
- No AWS credentials or services required

### Cognito mode details

- Authentication delegated to AWS Cognito user pools
- Tokens issued by Cognito, validated by API Gateway authorizer
- MFA managed by Cognito (TOTP + SMS)
- Password policies enforced by Cognito
- Events published to EventBridge

---

## Running Tests

```bash
# Full unit test suite (1347 tests)
make test

# Without coverage
uv run python -m pytest tests/unit/ -q --no-cov
```

---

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

Full CRUD for organizations, users, roles, facilities, screens, plus:
- `POST /internal/v1/onboarding` — tenant onboarding (org + facility + admin user in one call)
- `GET /internal/v1/tenant-data/{org_id}/...` — read-only cross-tenant inspection
- `GET /internal/v1/tenant-data/{org_id}/audit-logs` — audit trail per tenant

---

## Project Structure

```
src/
├── auth/              JWT extraction, user claims model
├── core/              Database, middleware (tenant context, route isolation, RBAC)
├── exceptions/        Exception hierarchy (AppError base)
├── user_management/   Models, schemas, services, API routes, events
│   ├── api/           auth/, tenant/, internal/ routers
│   ├── services/      auth_service, cognito_service, local_auth_provider, ...
│   └── models/        SQLAlchemy models
├── listeners/         Audit logger, email sender, session revoker
├── logging/           Structured JSON logging
├── observability/     CloudWatch metrics helpers
├── config.py          Pydantic settings
├── constants.py       Platform constants
└── main.py            FastAPI app entry point

infra/                 AWS CDK infrastructure (Python)
tests/unit/            Unit tests (1347 tests, 95%+ coverage)
tests/e2e/             End-to-end tests (against deployed stack)
alembic/               Database migrations
openspec/              OpenSpec capability specifications
scripts/seed_local.py  Local admin user seed
```

---

## Environment Variables

### Always applicable

| Variable | Description | Default |
|----------|-------------|---------|
| `AUTH_PROVIDER` | `local` or `cognito` | `cognito` |
| `ENVIRONMENT` | Deployment environment | `development` |
| `LOG_LEVEL` | Logging level | `INFO` |

### Database

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | Full SQLAlchemy URL (wins over individual vars) | — |
| `DATABASE_HOST` | PostgreSQL host | `localhost` |
| `DATABASE_PORT` | PostgreSQL port | `5432` |
| `DATABASE_NAME` | Database name | `app` |
| `DATABASE_USER` | Database user | `app_user` |
| `DATABASE_PASSWORD` | Database password | — |

### Local mode (`AUTH_PROVIDER=local`)

| Variable | Description | Default |
|----------|-------------|---------|
| `JWT_SECRET_KEY` | HMAC key for signing local JWTs | `local-dev-secret` |

### Cognito mode (`AUTH_PROVIDER=cognito`)

| Variable | Description | Default |
|----------|-------------|---------|
| `COGNITO_USER_POOL_ID` | Cognito user pool ID | — |
| `COGNITO_APP_CLIENT_ID` | Cognito app client ID | — |
| `AWS_REGION` | AWS region | `us-east-1` |
| `EVENTBRIDGE_BUS_NAME` | EventBridge bus name | `app-events` |
| `SES_FROM_ADDRESS` | Email sender address | `noreply@example.com` |

---

## Troubleshooting

### `port is already allocated` when running `make bootstrap`

Another process is bound to port 5433 on your host. Either stop it, or edit `docker-compose.yml` to use a different port and update `LOCAL_DB_URL` in the `Makefile` to match.

### `DATABASE_PASSWORD must be set for local development`

`make dev-local` sets `DATABASE_URL` for you. If you're running uvicorn directly, export `DATABASE_URL=postgresql+asyncpg://app:app@localhost:5433/app` before starting.

### Migration fails with `index "ix_refresh_tokens_token_family" does not exist`

You have an old version of the migration file that unconditionally drops a table. Update to the latest — it wraps the drop in an existence check.

### Login returns 500 in Cognito mode

The user exists in Cognito but not in the PostgreSQL `users` table (or vice versa). Both sides must have the user with matching `cognito_sub`. See [Provision an internal admin in AWS](#provision-an-internal-admin-in-aws).

---

## License

MIT — see [LICENSE](LICENSE).
