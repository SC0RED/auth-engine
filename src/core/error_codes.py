"""Global error codes for the platform.

These codes apply to every endpoint and are the single source of truth
for error code string constants. Domain-specific codes (AUTH_, USER_, etc.)
are defined in each module's error_codes.py.

Reference: Platform spec Section 6.2.
"""

# 400 — Bad Request
VALIDATION_ERROR = "VALIDATION_ERROR"

# 401 — Unauthorized
INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
TOKEN_EXPIRED = "TOKEN_EXPIRED"

# 403 — Forbidden
ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
FORCE_PASSWORD_CHANGE = "FORCE_PASSWORD_CHANGE"
MFA_REQUIRED = "MFA_REQUIRED"
SSO_REQUIRED = "SSO_REQUIRED"
FORBIDDEN = "FORBIDDEN"

# 404 — Not Found
NOT_FOUND = "NOT_FOUND"

# 409 — Conflict
CONFLICT = "CONFLICT"

# 429 — Too Many Requests
RATE_LIMITED = "RATE_LIMITED"

# 500 — Internal Server Error
INTERNAL_ERROR = "INTERNAL_ERROR"
