# Single Sign-On (SSO)

## Requirements

### Requirement: SSO authorization redirect
The system SHALL provide an SSO initiation endpoint at `GET /auth/sso/authorize` that returns a redirect URL to the identity provider's OAuth2 authorization endpoint.

#### Scenario: Successful SSO redirect URL generation
- **WHEN** a client requests `/auth/sso/authorize?provider=<provider>`
- **THEN** the system SHALL return HTTP 200 with a `redirect_url` pointing to the identity provider's OAuth2 authorize endpoint
- **AND** the URL SHALL include `response_type=code`, `client_id`, and `identity_provider` parameters

#### Scenario: SSO not configured
- **WHEN** the identity provider's domain is not configured in settings
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_SSO_DISABLED`

### Requirement: SSO callback handling
The system SHALL provide an SSO callback endpoint at `POST /auth/sso/callback` to handle the identity provider's response after user authentication.

#### Scenario: Callback with authorization code (OIDC)
- **WHEN** the callback receives a `code` parameter
- **THEN** the system SHALL exchange the code for tokens with the identity provider
- **AND** return an access token and refresh token cookie (when implemented)

#### Scenario: Callback with SAML response
- **WHEN** the callback receives a `saml_response` parameter
- **THEN** the system SHALL validate the SAML assertion and extract user identity (when implemented)

#### Scenario: Callback with neither code nor SAML response
- **WHEN** the callback receives neither `code` nor `saml_response`
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_SSO_CODE_INVALID`

#### Scenario: SSO callback not yet implemented
- **WHEN** the SSO callback endpoint is called
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_SSO_DISABLED` and message "SSO callback not yet implemented"

### Requirement: SSO users cannot reset passwords
Users authenticated via SSO (SAML or OIDC) SHALL NOT be able to use native password reset flows.

#### Scenario: SSO user requests password reset
- **WHEN** a user with `authentication_provider` set to "saml" or "oidc" requests a password reset
- **THEN** the system SHALL return HTTP 400 with error code `AUTH_SSO_NATIVE_ONLY`

### Requirement: Authentication provider tracking
Each user record SHALL store the authentication method used (`authentication_provider` field) to enforce provider-specific constraints.

#### Scenario: Provider values
- **WHEN** a user authenticates
- **THEN** `authentication_provider` SHALL be one of: `"native"`, `"saml"`, `"oidc"`
- **AND** native users authenticate via username/password, SSO users via their provider
