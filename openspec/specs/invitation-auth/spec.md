# Invitation-Based Authentication

## Requirements

### Requirement: Accept invitation and set password
The system SHALL allow invited users to accept their invitation and set their password via `POST /auth/invitation/accept/{token}`. On success, the user is activated and logged in.

#### Scenario: Successful invitation acceptance
- **WHEN** a user submits a valid, non-expired invitation token and a password (min 8 chars)
- **THEN** the system SHALL look up the user by `invitation_token`
- **AND** set the password permanently with the identity provider
- **AND** update the user record: `status="active"`, `is_active=true`, `invitation_token=null`, `invitation_expires_at=null`, `force_password_change=false`
- **AND** authenticate with the identity provider to obtain tokens
- **AND** return HTTP 200 with `access_token`, `refresh_token` cookie
- **AND** publish a LOGIN_SUCCESS domain event

#### Scenario: Invalid invitation token
- **WHEN** the `token` path parameter does not match any user's `invitation_token`
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_INVITATION_INVALID`

#### Scenario: Expired invitation token
- **WHEN** the invitation token matches a user but `invitation_expires_at < now(UTC)`
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_INVITATION_EXPIRED`

#### Scenario: Weak password on invitation accept
- **WHEN** the provided password does not meet the identity provider's policy
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_PASSWORD_WEAK`

### Requirement: Invitation token structure
Invitation tokens SHALL be stored on the user record with an expiration timestamp. Tokens are single-use and cleared on acceptance.

#### Scenario: Token fields after acceptance
- **WHEN** an invitation is successfully accepted
- **THEN** the user record SHALL have `invitation_token=null` and `invitation_expires_at=null`
- **AND** the same token SHALL NOT be usable again

#### Scenario: Token expiration window
- **WHEN** an invitation is created
- **THEN** the `invitation_expires_at` SHALL be set according to the configurable `invitation_token_expire_hours` setting (default: 72 hours, range: 1-720)

### Requirement: Invitation acceptance activates the account
The invitation acceptance flow SHALL transition the user from "invited" to "active" status in a single atomic operation.

#### Scenario: Status transition
- **WHEN** an invited user accepts their invitation
- **THEN** `status` SHALL change from "invited" to "active"
- **AND** `is_active` SHALL change from `false` to `true`
- **AND** `force_password_change` SHALL be set to `false`
