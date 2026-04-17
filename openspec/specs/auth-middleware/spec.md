# Auth Middleware — JWT Claims, Tenant Context & Route Isolation

## Requirements

### Requirement: JWT claims extraction
The system SHALL extract the authenticated user's identity from the JWT token provided by the API gateway's authorizer and resolve a full set of user claims from the database.

#### Scenario: Valid JWT with known user
- **WHEN** a request arrives with a valid JWT containing a `sub` (subject) claim
- **THEN** the system SHALL look up the user by `cognito_sub` in the database
- **AND** populate `UserClaims` with: sub, email, user_id, organization_id, role_id, is_internal, facility_ids, has_all_facility_access, authentication_provider

#### Scenario: Valid JWT with unknown user
- **WHEN** a request has a valid JWT but the `sub` does not match any user in the database
- **THEN** the system SHALL return HTTP 401 with error code `INVALID_CREDENTIALS`

#### Scenario: Missing JWT
- **WHEN** a request to a protected endpoint has no authorization token
- **THEN** the system SHALL return HTTP 401 with message "Missing authentication token"

### Requirement: User claims caching per request
The system SHALL cache resolved user claims on the request object to avoid redundant database lookups within a single request lifecycle.

#### Scenario: Claims cached after first resolution
- **WHEN** user claims are resolved (e.g., by tenant context middleware)
- **THEN** subsequent calls to `get_current_user` within the same request SHALL use the cached claims without an additional database query

### Requirement: Tenant context middleware
The system SHALL enforce organization context for all authenticated requests (except public routes) via middleware that runs before endpoint handlers.

#### Scenario: Public routes bypass tenant context
- **WHEN** a request targets `/`, `/health`, or `/auth/*` routes
- **THEN** the tenant context middleware SHALL pass through without validation

#### Scenario: Tenant user with active organization
- **WHEN** an authenticated tenant user's organization has `is_active=true`
- **THEN** the middleware SHALL set `organization_id` on the request state
- **AND** allow the request to proceed

#### Scenario: Tenant user with suspended organization
- **WHEN** an authenticated tenant user's organization has `is_active=false`
- **THEN** the middleware SHALL return HTTP 403 with code `FORBIDDEN` and message "Organization is not active"

#### Scenario: Tenant user with no organization
- **WHEN** an authenticated non-internal user has no `organization_id`
- **THEN** the middleware SHALL return HTTP 403 with code `FORBIDDEN` and message "Organization context required"

#### Scenario: Internal user bypass
- **WHEN** an authenticated user has `is_internal=true`
- **THEN** the tenant context middleware SHALL allow the request to proceed regardless of organization status

### Requirement: Route isolation middleware
The system SHALL enforce strict separation between tenant routes (`/api/v1/*`) and internal admin routes (`/internal/v1/*`).

#### Scenario: Tenant user accessing tenant routes
- **WHEN** a user with `is_internal=false` accesses `/api/v1/*`
- **THEN** the request SHALL proceed normally

#### Scenario: Tenant user accessing internal routes
- **WHEN** a user with `is_internal=false` accesses `/internal/v1/*`
- **THEN** the system SHALL return HTTP 403 with code `FORBIDDEN` and message "Tenant users cannot access internal routes"

#### Scenario: Internal user accessing internal routes
- **WHEN** a user with `is_internal=true` accesses `/internal/v1/*`
- **THEN** the request SHALL proceed normally

#### Scenario: Internal user accessing tenant routes
- **WHEN** a user with `is_internal=true` accesses `/api/v1/*`
- **THEN** the system SHALL return HTTP 403 with code `FORBIDDEN` and message "Internal users cannot access tenant routes"

#### Scenario: Auth routes bypass isolation
- **WHEN** a request targets `/auth/*`
- **THEN** the route isolation middleware SHALL pass through without checking internal/tenant status

### Requirement: Role-based permission checking
The system SHALL enforce fine-grained permissions on endpoints using a `check_requires_permission(screen_code, action)` dependency that validates the user's role grants the required permission.

#### Scenario: User with required permission
- **WHEN** an authenticated user's role includes a permission matching the required screen code and action
- **THEN** the request SHALL proceed to the endpoint handler

#### Scenario: User without required permission
- **WHEN** an authenticated user's role does NOT include the required permission
- **THEN** the system SHALL return HTTP 403 with error code `FORBIDDEN`

#### Scenario: Internal users have all permissions
- **WHEN** an authenticated user has `is_internal=true`
- **THEN** the permission check SHALL always pass (wildcard access)

#### Scenario: Permission cache
- **WHEN** a permission check is performed for a role
- **THEN** the system SHALL cache the role's permissions in memory with a 60-second TTL
- **AND** subsequent permission checks for the same role within the TTL SHALL use the cache

### Requirement: Middleware execution order
The middleware stack SHALL execute in a defined order to ensure security constraints are applied correctly.

#### Scenario: Middleware ordering
- **WHEN** a request enters the middleware stack
- **THEN** execution order SHALL be: (1) Logging, (2) Tenant context resolution, (3) Route isolation, (4) Endpoint handler with permission checks

### Requirement: UserClaims data model
The user claims object SHALL contain all fields necessary for downstream authorization decisions within a single request.

#### Scenario: Required claim fields
- **WHEN** user claims are resolved from the database
- **THEN** the claims object SHALL contain: `sub` (identity provider subject), `email`, `user_id` (internal UUID), `organization_id` (nullable), `role_id` (nullable), `is_internal` (boolean), `facility_ids` (list of UUIDs), `has_all_facility_access` (boolean), `authentication_provider` (string)
