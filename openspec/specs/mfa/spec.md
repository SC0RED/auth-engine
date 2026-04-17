# Multi-Factor Authentication (MFA)

## Requirements

### Requirement: TOTP MFA setup
The system SHALL allow authenticated users to set up TOTP-based MFA via `POST /auth/mfa/setup` with `mfa_type: "TOTP"`. The user MUST re-authenticate with their current password.

#### Scenario: Successful TOTP setup
- **WHEN** an authenticated user submits `mfa_type: "TOTP"` and a valid `current_password`
- **THEN** the system SHALL re-authenticate with the identity provider to obtain a fresh access token
- **AND** associate a TOTP software token with the user's account
- **AND** return HTTP 200 with `secret_key` (for QR code generation) and setup instructions

#### Scenario: Invalid password during MFA setup
- **WHEN** the `current_password` is incorrect
- **THEN** the system SHALL return HTTP 401 with error code `INVALID_CREDENTIALS`

### Requirement: SMS MFA setup
The system SHALL allow authenticated users to initiate SMS-based MFA via `POST /auth/mfa/setup` with `mfa_type: "SMS"`.

#### Scenario: SMS MFA initiation
- **WHEN** an authenticated user submits `mfa_type: "SMS"` with a valid `current_password`
- **THEN** the system SHALL return HTTP 200 with a message indicating SMS MFA setup has been initiated

### Requirement: MFA verification (complete login)
The system SHALL allow users to complete MFA-gated login via `POST /auth/mfa/verify` by providing the MFA code and session from the login challenge.

#### Scenario: Successful MFA verification
- **WHEN** a user submits a valid `mfa_code` and `mfa_session` from a prior login challenge
- **THEN** the system SHALL respond to the identity provider's SOFTWARE_TOKEN_MFA challenge
- **AND** resolve the user from the challenge response
- **AND** return HTTP 200 with `access_token`, `refresh_token` cookie
- **AND** update `last_login_at` on the user record
- **AND** publish a LOGIN_SUCCESS domain event

#### Scenario: Invalid MFA code
- **WHEN** the `mfa_code` does not match
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_MFA_INVALID`

#### Scenario: User not found after MFA verification
- **WHEN** the MFA verification succeeds but the username from the challenge cannot be resolved to a user
- **THEN** the system SHALL return HTTP 404 with error code `NOT_FOUND`

#### Scenario: Missing username in challenge response
- **WHEN** the identity provider response does not contain a username in the challenge parameters
- **THEN** the system SHALL return HTTP 401 with message "MFA verification failed"

### Requirement: MFA setup requires re-authentication
The system SHALL require the user's current password when setting up MFA to prevent unauthorized MFA enrollment on compromised sessions.

#### Scenario: Re-authentication before token association
- **WHEN** a user initiates MFA setup
- **THEN** the system SHALL authenticate with the identity provider using the user's current password before associating MFA tokens
