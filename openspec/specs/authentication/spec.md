# Authentication — Core Login, Logout & Token Management

## Requirements

### Requirement: Native login with username or email
The system SHALL authenticate users via `POST /auth/login` accepting either a username or email as the login identifier, along with a password. On success, the system SHALL return an access token (JWT) with a 3600-second TTL and set an HttpOnly refresh token cookie.

#### Scenario: Successful login with username
- **WHEN** a user submits valid username and password
- **THEN** the system SHALL return HTTP 200 with `access_token`, `token_type: "Bearer"`, `expires_in: 3600`
- **AND** set a `refresh_token` cookie (HttpOnly, Secure, SameSite=Strict, max-age=604800)
- **AND** update `last_login_at` on the user record
- **AND** publish a LOGIN_SUCCESS domain event

#### Scenario: Successful login with email
- **WHEN** a user submits their email address (instead of username) and valid password
- **THEN** the system SHALL authenticate identically to username login

#### Scenario: Invalid credentials
- **WHEN** a user submits an incorrect password or non-existent username/email
- **THEN** the system SHALL return HTTP 401 with error code `INVALID_CREDENTIALS`
- **AND** publish a LOGIN_FAILED domain event

#### Scenario: Deactivated user attempts login
- **WHEN** a user with status "deactivated" or `is_active=false` attempts login
- **THEN** the system SHALL return HTTP 401 with error code `AUTH_USER_DEACTIVATED`
- **AND** publish a LOGIN_FAILED domain event

#### Scenario: Invited user attempts login
- **WHEN** a user with status "invited" attempts login
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_USER_INVITED`

#### Scenario: Suspended organization user attempts login
- **WHEN** a user whose organization has `is_active=false` attempts login
- **THEN** the system SHALL return HTTP 401 with error code `AUTH_ORG_SUSPENDED`
- **AND** publish a LOGIN_FAILED domain event

#### Scenario: Login triggers MFA challenge
- **WHEN** the identity provider returns an MFA challenge (SOFTWARE_TOKEN_MFA or SMS_MFA)
- **THEN** the system SHALL return HTTP 200 with `mfa_required: true`, `mfa_session: "<session>"`, and empty `access_token`
- **AND** SHALL NOT set a refresh token cookie

#### Scenario: Login triggers force password change
- **WHEN** the identity provider returns a NEW_PASSWORD_REQUIRED challenge
- **THEN** the system SHALL return HTTP 200 with `force_password_change: true`, `mfa_session: "<session>"`, and empty `access_token`
- **AND** SHALL NOT set a refresh token cookie

### Requirement: Token refresh
The system SHALL allow refreshing an access token via `POST /auth/refresh` using the refresh token stored in the HttpOnly cookie.

#### Scenario: Successful token refresh
- **WHEN** a request to `/auth/refresh` includes a valid `refresh_token` cookie
- **THEN** the system SHALL return HTTP 200 with a new `access_token` and `expires_in: 3600`
- **AND** set the same refresh token value back in the cookie

#### Scenario: Missing refresh token
- **WHEN** a request to `/auth/refresh` has no `refresh_token` cookie
- **THEN** the system SHALL return HTTP 401 with error code `INVALID_CREDENTIALS`

### Requirement: Logout
The system SHALL allow authenticated users to log out via `POST /auth/logout`, revoking the refresh token and clearing the cookie.

#### Scenario: Successful logout with refresh token
- **WHEN** an authenticated user calls `/auth/logout` with a `refresh_token` cookie present
- **THEN** the system SHALL revoke the refresh token with the identity provider
- **AND** clear the `refresh_token` cookie (max-age=0)
- **AND** publish a USER_LOGOUT domain event

#### Scenario: Logout without refresh token
- **WHEN** an authenticated user calls `/auth/logout` without a `refresh_token` cookie
- **THEN** the system SHALL clear any cookie and publish the USER_LOGOUT event
- **AND** SHALL NOT attempt to revoke a token

#### Scenario: Logout requires user identity
- **WHEN** `/auth/logout` is called and the user_id cannot be resolved from the token
- **THEN** the system SHALL return HTTP 401 with message "User ID is required"

### Requirement: Login request validation
The system SHALL validate login request fields before attempting authentication.

#### Scenario: Empty username
- **WHEN** a login request has an empty or missing `username` field
- **THEN** the system SHALL return HTTP 400 (validation error)

#### Scenario: Empty password
- **WHEN** a login request has an empty or missing `password` field
- **THEN** the system SHALL return HTTP 400 (validation error)

### Requirement: User status validation order
The system SHALL validate user status before attempting identity provider authentication to avoid leaking authentication state for invalid accounts.

#### Scenario: Validation order
- **WHEN** a login request is received
- **THEN** the system SHALL check in order: (1) user existence, (2) invited status, (3) deactivated status, (4) organization active status, (5) identity provider authentication

### Requirement: Refresh token cookie configuration
All refresh token cookies SHALL use security-hardened settings.

#### Scenario: Cookie attributes
- **WHEN** a refresh token cookie is set (login, refresh, invitation accept, MFA verify)
- **THEN** the cookie SHALL have: key=`refresh_token`, HttpOnly=true, Secure=true, SameSite=Strict, max-age=604800 (7 days)
