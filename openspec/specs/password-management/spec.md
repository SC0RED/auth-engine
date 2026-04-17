# Password Management

## Requirements

### Requirement: Change password for authenticated user
The system SHALL allow authenticated users to change their password via `POST /auth/password/change`. The user MUST provide their current password for re-verification.

#### Scenario: Successful password change
- **WHEN** an authenticated user submits a valid `current_password` and `new_password` (min 8 chars)
- **THEN** the system SHALL re-authenticate the user with the identity provider to verify the current password
- **AND** set the new password as permanent
- **AND** perform a global sign-out (invalidate all active sessions)
- **AND** publish a PASSWORD_CHANGED domain event
- **AND** return HTTP 200 with `"message": "Password changed successfully"`

#### Scenario: Incorrect current password
- **WHEN** the `current_password` does not match the user's actual password
- **THEN** the system SHALL return HTTP 401 with error code `INVALID_CREDENTIALS`

#### Scenario: Weak new password
- **WHEN** the `new_password` does not meet the identity provider's password policy
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_PASSWORD_WEAK`

#### Scenario: New password too short
- **WHEN** `new_password` is less than 8 characters
- **THEN** the system SHALL return HTTP 400 (validation error)

### Requirement: First-login password change
The system SHALL allow users with a forced password change to set a new password via `POST /auth/password/change-first-login`, returning tokens on success.

#### Scenario: Successful first-login password change
- **WHEN** a user with `force_password_change=true` submits current (temporary) and new password
- **THEN** the system SHALL authenticate with the identity provider
- **AND** verify a NEW_PASSWORD_REQUIRED challenge is returned
- **AND** respond to the challenge with the new password
- **AND** set `force_password_change=false` on the user record
- **AND** return HTTP 200 with `access_token`, `refresh_token` cookie

#### Scenario: Password change not required
- **WHEN** a user without a pending password change challenge calls this endpoint
- **THEN** the system SHALL return HTTP 401 with message "Password change not required"

### Requirement: Forgot password (request reset code)
The system SHALL allow users to request a password reset code via `POST /auth/password/reset-request`. The system MUST NOT reveal whether the email exists (user enumeration prevention).

#### Scenario: Known email address
- **WHEN** a user submits a registered email address
- **THEN** the system SHALL trigger a reset code delivery via the identity provider
- **AND** publish a PASSWORD_RESET_REQUESTED domain event
- **AND** return HTTP 200 with `"message": "If an account exists, a reset code has been sent"`

#### Scenario: Unknown email address
- **WHEN** a user submits an email that is not registered
- **THEN** the system SHALL return HTTP 200 with the same generic message
- **AND** SHALL NOT reveal that the account does not exist

#### Scenario: SSO user requests password reset
- **WHEN** a user with `authentication_provider != "native"` requests a password reset
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_SSO_NATIVE_ONLY`

### Requirement: Reset password with code
The system SHALL allow users to set a new password using a reset code via `POST /auth/password/reset`.

#### Scenario: Successful password reset
- **WHEN** a user submits a valid email, reset code, and new password (min 8 chars)
- **THEN** the system SHALL confirm the reset with the identity provider
- **AND** perform a global sign-out (invalidate all sessions)
- **AND** return HTTP 200 with `"message": "Password reset successfully"`

#### Scenario: Invalid reset code
- **WHEN** the reset code does not match
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_RESET_CODE_INVALID`

#### Scenario: Expired reset code
- **WHEN** the reset code has expired
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_RESET_CODE_EXPIRED`

#### Scenario: User not found
- **WHEN** no user exists with the provided email
- **THEN** the system SHALL return HTTP 404 with error code `NOT_FOUND`
