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

## Quick Start

```bash
# Install dependencies
uv sync --dev

# Run locally
make run

# Run tests
make test
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | — |
| `COGNITO_USER_POOL_ID` | AWS Cognito user pool ID | — |
| `COGNITO_CLIENT_ID` | Cognito app client ID | — |
| `AWS_REGION` | AWS region | `us-east-1` |
| `ENVIRONMENT` | deployment environment | `development` |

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
```
