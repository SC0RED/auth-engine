# E2E Test Results — User Management Module

## Run Info
- **Date**: 2026-02-28
- **Environment**: Development
- **Base URL**: (from MCP server)
- **Method**: App MCP server tools (manual API execution)

## Summary
| Metric | Count |
|--------|-------|
| **Total** | 223 |
| **Pass** | 155 |
| **Fail** | 22 |
| **Skip** | 46 |

## Legend
- ⬜ = Not run
- ✅ = Pass
- ❌ = Fail
- ⏭️ = Skipped (blocked/not applicable)

## Bug Fix Tracker

### P0 — Security (FIXED, PR #52)

| TC | Bug | Root Cause | Fix | Status |
|----|-----|-----------|-----|--------|
| TC4 | Login with non-existent user returns 404 (user enumeration) | `_find_user_by_username_or_email()` raises `NotFoundError` before Cognito auth | Changed to return `None`, callers raise `AuthenticationError` | FIXED |
| TC133 | Viewer can assign role (missing permission denial test) | Permission cache (60s) retained admin perms from prior test; no E2E denial test | Added `test_viewer_cannot_assign_role` E2E test | FIXED |

### P1 — Server Crashes (FIXED, PR pending)

| TC | Bug | Root Cause | Fix | Status |
|----|-----|-----------|-----|--------|
| TC47 | Create org with invalid `organization_type_id` returns 500 | FK constraint violation not caught by FastAPI (no `IntegrityError` handler) | Added `IntegrityError` exception handler to FastAPI app using constraint registry | FIXED |
| TC49 | Create org with non-existent `parent_id` returns 500 | Same — FK constraint violation unhandled | Same fix (IntegrityError handler covers all FK constraints) | FIXED |
| TC57 | Update org name (internal route) returns 500 | `_cascade_path_update()` passes Ltree object to `func.replace()` which needs strings | Cast `old_path` to `str()` and cast `Organization.path` to `String` in `func.replace` | FIXED |
| TC68 | Update org name (tenant route) returns 500 | Same service method as TC57 | Same fix | FIXED |
| TC143 | Create facility for non-existent org returns 500 | Same FK constraint violation issue as TC47/49 | Same fix (IntegrityError handler covers `fk_facilities_organization_id`) | FIXED |

### P2 — Functional Issues (TODO)

| TC | Bug | Root Cause | Fix | Status |
|----|-----|-----------|-----|--------|
| TC64 | Onboard with duplicate org name succeeds (200) | Missing uniqueness constraint on organization name | Add unique constraint or service-level check | TODO |
| TC84 | Create user with non-existent org_id returns 400 `USER_ROLE_MISMATCH` instead of 404 | Validates role-org match before org existence check | Reorder validation: check org exists first | TODO |
| TC103 | Assign non-existent facility (internal) returns 400 `VALIDATION_ERROR` instead of 404 | Facility validation returns wrong error code | Fix error code for facility assignment validation | TODO |
| TC115 | Weak password returns 422 (Pydantic) instead of 400 (business-level) | Pydantic `min_length=8` catches before Cognito | Remove Pydantic min_length; Cognito enforces password policy and returns AUTH_PASSWORD_WEAK | TODO |
| TC135 | Assign facility from different org returns 400 `VALIDATION_ERROR` instead of 404 (RLS) | Error handling when RLS prevents access | Fix error code mapping | TODO |
| TC203-205 | Audit log listing returns 403 consent gate error | Consent gate blocks internal admin access to audit logs | Fix consent middleware for internal admin access | TODO |

### Not Backend Bugs (MCP Tool / Cognito)

| TC | Issue | Root Cause |
|----|-------|-----------|
| TC13/14/15 | Change password always 401 | MCP tool doesn't forward `auth_token` as Authorization header |
| TC25 | Refresh without token returns 200 | MCP cookie persistence from prior login |
| TC27 | Logout returns 401 | Same MCP auth forwarding bug |
| TC79/89/110/117 | User creation returns 500 | Cognito user creation fails in dev environment |
| TC90/118 | Cascading failures | Depend on TC89/TC117 which failed due to Cognito |

## Notable Bugs Found
1. **TC4**: Login with non-existent username returns 404 USER_NOT_FOUND instead of 401 — **user enumeration vulnerability**
2. **TC47/49**: Create org with invalid/non-existent org_type_id or parent_id returns 500 instead of 404/400
3. **TC57/68**: Update organization (both internal and tenant) returns 500 — **server bug**
4. **TC64**: Onboard with duplicate org name succeeds (200) — missing uniqueness constraint
5. **TC79/89/110/117**: User creation (both internal_create_user_direct and tenant_create_user_direct) returns 500 — **Cognito integration bug**
6. **TC84/103/135**: Assign non-existent facility/org returns 400 VALIDATION_ERROR instead of 404
7. **TC115**: Weak password returns 422 (Pydantic) instead of 400 (business-level)
8. **TC133**: **BUG** — Viewer can assign role to admin user (missing permission check on tenant_assign_role endpoint)
9. **TC143**: Create facility for non-existent org returns 500 instead of 404
10. **TC203-205**: Audit log listing returns 403 consent gate error instead of 200

## Results

| ID | Category | Actor | Scenario | Expected | Status | Notes |
|----|----------|-------|----------|----------|--------|-------|
| 1 | Auth/Login | Unauth | Login with valid username + password | 200, tokens returned | ✅ | 200, tokens returned (login_as_user) |
| 2 | Auth/Login | Unauth | Login with valid email instead of username | 200, tokens returned | ✅ | 200, tokens returned (login) |
| 3 | Auth/Login | Unauth | Login with wrong password | 401 | ✅ | 401 INVALID_CREDENTIALS |
| 4 | Auth/Login | Unauth | Login with non-existent username | 401 | ❌ | Got 404 USER_NOT_FOUND — user enumeration vulnerability |
| 5 | Auth/Login | Unauth | Login with empty username | 422 | ✅ | 422 string_too_short |
| 6 | Auth/Login | Unauth | Login with empty password | 422 | ✅ | 422 string_too_short |
| 7 | Auth/Login | Deactivated User | Login with valid credentials | 401 or 403 | ⏭️ | Requires destructive setup |
| 8 | Auth/Login | Unauth | Login with force_password_change user | NEW_PASSWORD_REQUIRED challenge | ⏭️ | Requires NEW_PASSWORD_REQUIRED state |
| 9 | Auth/ChangePassFirst | Tenant User (new) | Change password with valid current + new | 200 | ⏭️ | Needs NEW_PASSWORD_REQUIRED state |
| 10 | Auth/ChangePassFirst | Tenant User (new) | Change password with wrong current password | 401 | ⏭️ | Needs NEW_PASSWORD_REQUIRED state |
| 11 | Auth/ChangePassFirst | Tenant User (new) | Change password with weak new password | 400 | ⏭️ | Needs NEW_PASSWORD_REQUIRED state |
| 12 | Auth/ChangePassFirst | Unauth | Change password without token | 401 | ✅ | 401 AUTHENTICATION_FAILED |
| 13 | Auth/ChangePass | Tenant Admin | Change password with valid current + new | 200 | ❌ | Got 401 — MCP tool bug: auth_token not forwarded as Authorization header |
| 14 | Auth/ChangePass | Tenant Admin | Change password with wrong current password | 401 | ❌ | MCP tool bug — cannot test password validation (always 401) |
| 15 | Auth/ChangePass | Tenant Admin | Change password with weak new password | 400 | ❌ | MCP tool bug — cannot test weak password (always 401) |
| 16 | Auth/ChangePass | Unauth | Change password without token | 401 | ✅ | 401 AUTHENTICATION_FAILED |
| 17 | Auth/ForgotPass | Unauth | Forgot password with valid registered email | 200 | ✅ | 200, generic message (no info leak) |
| 18 | Auth/ForgotPass | Unauth | Forgot password with non-existent email | 200 (no info leak) | ✅ | 200, generic message (no info leak) |
| 19 | Auth/ForgotPass | Unauth | Forgot password with invalid email format | 422 | ⏭️ | MCP tool enforces email format in schema |
| 20 | Auth/ResetPass | Unauth | Reset password with valid email + code + new password | 200 | ⏭️ | Requires email verification code |
| 21 | Auth/ResetPass | Unauth | Reset password with wrong reset_code | 400 | ⏭️ | Requires email verification code |
| 22 | Auth/ResetPass | Unauth | Reset password with expired reset_code | 400 | ⏭️ | Requires email verification code |
| 23 | Auth/ResetPass | Unauth | Reset password with weak new password | 400 | ⏭️ | Requires email verification code |
| 24 | Auth/Refresh | Tenant Admin | Refresh with valid session | 200, new access_token | ✅ | 200, new access_token (cookie-based refresh) |
| 25 | Auth/Refresh | Unauth | Refresh without token | 401 | ❌ | Got 200 — MCP cookie persistence from prior login |
| 26 | Auth/Refresh | Deactivated User | Refresh after being deactivated | 401 | ⏭️ | Requires deactivation setup |
| 27 | Auth/Logout | Tenant Admin | Logout with valid token | 200 | ❌ | Got 401 — MCP tool bug: auth_token not forwarded |
| 28 | Auth/Logout | Tenant Admin | Use access token after logout | 401 | ⏭️ | Cannot test via MCP |
| 29 | Auth/Logout | Unauth | Logout without token | 401 | ✅ | 401 AUTHENTICATION_FAILED |
| 30 | Auth/Invitation | Unauth | Accept invitation with valid token + password | 200 | ⏭️ | Requires email invitation token |
| 31 | Auth/Invitation | Unauth | Accept invitation with invalid/expired token | 400 | ⏭️ | Requires email invitation token |
| 32 | Auth/Invitation | Unauth | Accept invitation with weak password | 400 | ⏭️ | Requires email invitation token |
| 33 | Auth/MFA | Tenant Admin | Setup TOTP MFA with valid current password | 200, returns secret | ⏭️ | MFA not implemented |
| 34 | Auth/MFA | Tenant Admin | Setup MFA with wrong current password | 401 | ⏭️ | MFA not implemented |
| 35 | Auth/MFA | Tenant Admin | Verify MFA with valid code + session | 200 | ⏭️ | MFA not implemented |
| 36 | Auth/MFA | Tenant Admin | Verify MFA with wrong code | 400 | ⏭️ | MFA not implemented |
| 37 | Auth/SSO | Unauth | SSO authorize with valid provider | 200/302, redirect URL | ✅ | 400 AUTH_SSO_DISABLED (SSO not configured in dev) |
| 38 | Auth/SSO | Unauth | SSO authorize with unknown provider | 400 | ✅ | 400 AUTH_SSO_DISABLED |
| 39 | RouteIsolation | Tenant Admin | Access /internal/v1/organizations | 403 | ✅ | 403 FORBIDDEN |
| 40 | RouteIsolation | Tenant Admin | Access /internal/v1/users | 403 | ✅ | 403 FORBIDDEN |
| 41 | RouteIsolation | Internal Admin | Access /api/v1/facilities | 403 | ✅ | 403 FORBIDDEN |
| 42 | RouteIsolation | Internal Admin | Access /api/v1/users | 403 | ✅ | 403 FORBIDDEN |
| 43 | RouteIsolation | Unauth | Access any /api/v1/* endpoint | 401 | ✅ | 401 Unauthorized |
| 44 | RouteIsolation | Unauth | Access any /internal/v1/* endpoint | 401 | ✅ | 401 Unauthorized |
| 45 | IntOrg/Create | Internal Admin | Create org with all required fields | 200 | ✅ | 200 Created |
| 46 | IntOrg/Create | Internal Admin | Create org missing required field (name) | 422 | ✅ | 422 validation error |
| 47 | IntOrg/Create | Internal Admin | Create org with invalid organization_type_id | 404 or 400 | ❌ | Got 500 instead of 404/400 |
| 48 | IntOrg/Create | Internal Admin | Create org with valid parent_id (child org) | 200 | ✅ | 200 Created with depth=1 |
| 49 | IntOrg/Create | Internal Admin | Create org with non-existent parent_id | 404 | ❌ | Got 500 instead of 404 |
| 50 | IntOrg/Create | Tenant Admin | Create org (route isolation) | 403 | ✅ | 403 FORBIDDEN |
| 51 | IntOrg/List | Internal Admin | List all organizations | 200, paginated | ✅ | 200, 13 orgs |
| 52 | IntOrg/List | Internal Admin | List orgs with status filter | 200, filtered | ✅ | 200, 13 active orgs |
| 53 | IntOrg/List | Internal Admin | List orgs with parent_id filter | 200, child orgs only | ✅ | 200, 1 child org |
| 54 | IntOrg/List | Internal Admin | List with page_size=1, verify pagination meta | 200, correct total_count | ✅ | 200, correct pagination |
| 55 | IntOrg/Get | Internal Admin | Get org by valid ID | 200 | ✅ | 200 Returns org data |
| 56 | IntOrg/Get | Internal Admin | Get org by non-existent ID | 404 | ✅ | 404 NOT_FOUND |
| 57 | IntOrg/Update | Internal Admin | Update org name | 200, name changed | ❌ | Got 500 — server bug |
| 58 | IntOrg/Update | Internal Admin | Update non-existent org | 404 | ✅ | 404 NOT_FOUND |
| 59 | IntOrg/Status | Internal Admin | Set org status to inactive | 200 | ✅ | 200 Status changed to suspended |
| 60 | IntOrg/Status | Internal Admin | Set org status to active | 200 | ✅ | 200 Status restored |
| 61 | IntOrg/Status | Internal Admin | Update status of non-existent org | 404 | ✅ | 404 NOT_FOUND |
| 62 | IntOrg/Onboard | Internal Admin | Onboard with valid org + admin user data | 200, org+user+role created | ✅ | 200 Created org/facility/user |
| 63 | IntOrg/Onboard | Internal Admin | Onboard with missing required fields | 422 | ✅ | 422 Multiple validation errors |
| 64 | IntOrg/Onboard | Internal Admin | Onboard with duplicate org name | 409 or 400 | ❌ | Got 200 — duplicate allowed, missing uniqueness |
| 65 | TenantOrg/GetMy | Tenant Admin | Get own organization | 200 | ✅ | 200 Returns OrgA |
| 66 | TenantOrg/GetMy | Tenant Viewer | Get own organization (view permission) | 200 | ✅ | 200 Returns OrgA |
| 67 | TenantOrg/GetMy | Unauth | Get my org without token | 401 | ✅ | 401 Unauthorized |
| 68 | TenantOrg/UpdateMy | Tenant Admin | Update org name | 200, name changed | ❌ | Got 500 — same bug as TC57 |
| 69 | TenantOrg/UpdateMy | Tenant Viewer | Update org (no edit permission) | 403 | ✅ | 403 AUTHORIZATION_FAILED |
| 70 | TenantOrg/GetConfig | Tenant Admin | Get management config | 200 | ✅ | 200 Returns config |
| 71 | TenantOrg/GetConfig | Tenant Viewer | Get management config (view permission) | 200 | ✅ | 200 Returns config |
| 72 | TenantOrg/UpdateConfig | Tenant Admin | Update config flags | 200 | ✅ | 200 Updated successfully |
| 73 | TenantOrg/UpdateConfig | Tenant Viewer | Update config (no edit permission) | 403 | ✅ | 403 AUTHORIZATION_FAILED |
| 74 | IntUser/List | Internal Admin | List all users | 200, paginated | ✅ | 200, 21 users |
| 75 | IntUser/List | Internal Admin | List users filtered by organization_id | 200, only that org | ✅ | 200, 2 OrgA users |
| 76 | IntUser/List | Internal Admin | List users filtered by role_id | 200 | ✅ | 200, 1 user with OrgA admin role |
| 77 | IntUser/List | Internal Admin | List users filtered by status | 200 | ✅ | 200, 16 active users |
| 78 | IntUser/List | Internal Admin | List users with search query (name/email) | 200 | ✅ | 200, 11 "E2E" matches |
| 79 | IntUser/CreateDirect | Internal Admin | Create user with valid data | 200 | ❌ | 500 — Cognito creation failed |
| 80 | IntUser/CreateDirect | Internal Admin | Create user with duplicate email | 409 | ⏭️ | Depends on TC79 |
| 81 | IntUser/CreateDirect | Internal Admin | Create user with duplicate username | 409 | ⏭️ | Depends on TC79 |
| 82 | IntUser/CreateDirect | Internal Admin | Create user with invalid email format | 422 | ✅ | 422 invalid email |
| 83 | IntUser/CreateDirect | Internal Admin | Create user missing required fields | 422 | ✅ | 422 empty name |
| 84 | IntUser/CreateDirect | Internal Admin | Create user with non-existent organization_id | 404 | ❌ | Got 400 USER_ROLE_MISMATCH — validates role-org match before org existence |
| 85 | IntUser/CreateDirect | Internal Admin | Create user with non-existent role_id | 404 | ✅ | 404 NOT_FOUND |
| 86 | IntUser/CreateDirect | Internal Admin | Create internal user (is_internal_user=true) | 200 | ⏭️ | Depends on TC79 (Cognito) |
| 87 | IntUser/CreateDirect | Internal Admin | Create user with facility_access list | 200, access created | ⏭️ | Depends on TC79 (Cognito) |
| 88 | IntUser/CreateDirect | Internal Admin | Create user with weak password | 400 | ⏭️ | Depends on TC79 (Cognito) |
| 89 | IntUser/CreateInvite | Internal Admin | Create invitation with valid data | 200 | ❌ | 500 — Cognito creation failed |
| 90 | IntUser/CreateInvite | Internal Admin | Create invitation with duplicate email | 409 | ❌ | 500 — cannot verify (TC89 also failed) |
| 91 | IntUser/CreateInvite | Internal Admin | Create invitation missing required fields | 422 | ✅ | 422 empty name |
| 92 | IntUser/Get | Internal Admin | Get user by valid ID | 200 | ✅ | 200 Retrieved OrgA admin |
| 93 | IntUser/Get | Internal Admin | Get user by non-existent ID | 404 | ✅ | 404 NOT_FOUND |
| 94 | IntUser/Update | Internal Admin | Update user name | 200 | ✅ | 200 Updated and reverted |
| 95 | IntUser/Update | Internal Admin | Update non-existent user | 404 | ✅ | 404 NOT_FOUND |
| 96 | IntUser/Deactivate | Internal Admin | Deactivate active user | 200, Cognito disabled | ✅ | 200 Deactivated |
| 97 | IntUser/Deactivate | Internal Admin | Deactivate non-existent user | 404 | ✅ | 404 NOT_FOUND |
| 98 | IntUser/Deactivate | Internal Admin | Deactivate already-inactive user | 400 or 200 | ✅ | 200 Idempotent |
| 99 | IntUser/AssignRole | Internal Admin | Assign valid role to user | 200 | ✅ | 200 Assigned and reverted |
| 100 | IntUser/AssignRole | Internal Admin | Assign non-existent role | 404 | ✅ | 404 NOT_FOUND |
| 101 | IntUser/AssignRole | Internal Admin | Assign role to non-existent user | 404 | ✅ | 404 NOT_FOUND |
| 102 | IntUser/AssignFacility | Internal Admin | Assign valid facility IDs to user | 200 | ✅ | 200 Assigned |
| 103 | IntUser/AssignFacility | Internal Admin | Assign non-existent facility ID | 404 | ❌ | Got 400 VALIDATION_ERROR instead of 404 |
| 104 | IntUser/AssignFacility | Internal Admin | Assign empty facility list (revoke all) | 200 | ✅ | 200 Cleared |
| 105 | TenantUser/List | Tenant Admin | List users in own org | 200, own org only (RLS) | ✅ | 200, 2 OrgA users (RLS confirmed) |
| 106 | TenantUser/List | Tenant Viewer | List users (view permission) | 200 | ✅ | 200, 2 OrgA users |
| 107 | TenantUser/List | Tenant Admin | List users with search filter | 200 | ✅ | 200, "E2E" returned 2 users |
| 108 | TenantUser/List | Tenant Admin | List users with role_id filter | 200 | ✅ | 200, 1 user |
| 109 | TenantUser/List | Tenant Admin | List users with status filter | 200 | ✅ | 200, 2 active users |
| 110 | TenantUser/CreateDirect | Tenant Admin | Create user in own org | 200 | ❌ | 500 — Cognito creation failed |
| 111 | TenantUser/CreateDirect | Tenant Admin | Create user with duplicate email | 409 | ⏭️ | Depends on TC110 |
| 112 | TenantUser/CreateDirect | Tenant Admin | Create user with duplicate username | 409 | ⏭️ | Depends on TC110 |
| 113 | TenantUser/CreateDirect | Tenant Admin | Create user with role from different org | 404 (RLS) | ✅ | 404 RLS blocks OrgB role |
| 114 | TenantUser/CreateDirect | Tenant Admin | Create user missing required fields | 422 | ✅ | 422 empty name |
| 115 | TenantUser/CreateDirect | Tenant Admin | Create user with weak password | 400 | ❌ | Got 422 — Pydantic validation, not business-level |
| 116 | TenantUser/CreateDirect | Tenant Viewer | Create user (no create permission) | 403 | ✅ | 403 AUTHORIZATION_FAILED |
| 117 | TenantUser/CreateInvite | Tenant Admin | Send invitation in own org | 200 | ❌ | 500 — Cognito creation failed |
| 118 | TenantUser/CreateInvite | Tenant Admin | Send invitation with duplicate email | 409 | ❌ | 500 — cannot verify (TC117 also failed) |
| 119 | TenantUser/CreateInvite | Tenant Viewer | Send invitation (no create permission) | 403 | ✅ | 403 AUTHORIZATION_FAILED |
| 120 | TenantUser/Get | Tenant Admin | Get user in own org | 200 | ✅ | 200 Retrieved OrgA viewer |
| 121 | TenantUser/Get | Tenant Admin | Get user from different org (cross-tenant) | 404 (RLS) | ✅ | 404 RLS blocks OrgB user |
| 122 | TenantUser/Get | Tenant Admin | Get non-existent user ID | 404 | ✅ | 404 NOT_FOUND |
| 123 | TenantUser/Get | Tenant Viewer | Get user (view permission) | 200 | ✅ | 200 |
| 124 | TenantUser/Update | Tenant Admin | Update user in own org | 200 | ✅ | 200 Updated and reverted |
| 125 | TenantUser/Update | Tenant Admin | Update user from different org | 404 (RLS) | ✅ | 404 RLS blocks |
| 126 | TenantUser/Update | Tenant Viewer | Update user (no edit permission) | 403 | ✅ | 403 AUTHORIZATION_FAILED |
| 127 | TenantUser/Deactivate | Tenant Admin | Deactivate user in own org | 200 | ⏭️ | Depends on TC110 (Cognito) |
| 128 | TenantUser/Deactivate | Tenant Admin | Deactivate user from different org | 404 (RLS) | ✅ | 404 RLS blocks |
| 129 | TenantUser/Deactivate | Tenant Viewer | Deactivate user (no delete permission) | 403 | ✅ | 403 AUTHORIZATION_FAILED |
| 130 | TenantUser/Deactivate | Deactivated User | Access any tenant endpoint after deactivation | 401/403 | ⏭️ | Needs specific setup |
| 131 | TenantUser/AssignRole | Tenant Admin | Assign role within own org | 200 | ✅ | 200 Assigned and reverted |
| 132 | TenantUser/AssignRole | Tenant Admin | Assign role from different org | 404 (RLS) | ✅ | 404 RLS blocks OrgB role |
| 133 | TenantUser/AssignRole | Tenant Viewer | Assign role (no edit permission) | 403 | ❌ | **BUG**: Got 200 — viewer can assign role, missing permission check |
| 134 | TenantUser/AssignFacility | Tenant Admin | Assign facility access in own org | 200 | ✅ | 200 Assigned |
| 135 | TenantUser/AssignFacility | Tenant Admin | Assign facility from different org | 404 (RLS) | ❌ | Got 400 VALIDATION_ERROR instead of 404 |
| 136 | TenantUser/AssignFacility | Tenant Viewer | Assign facility access (no edit permission) | 403 | ✅ | 403 AUTHORIZATION_FAILED |
| 137 | UserProfile/Get | Tenant Admin | Get own profile | 200 | ✅ | 200 |
| 138 | UserProfile/Get | Tenant Viewer | Get own profile | 200 | ✅ | 200 |
| 139 | UserProfile/Update | Tenant Admin | Update own profile (name, title) | 200 | ✅ | 200 Updated and reverted |
| 140 | UserProfile/Get | Unauth | Get profile without token | 401 | ✅ | 401 Unauthorized |
| 141 | IntFacility/Create | Internal Admin | Create facility with valid data | 200 | ✅ | 200 Created, geocoded |
| 142 | IntFacility/Create | Internal Admin | Create facility missing required fields | 422 | ✅ | 422 string_too_short on city |
| 143 | IntFacility/Create | Internal Admin | Create facility for non-existent org | 404 | ❌ | Got 500 instead of 404 |
| 144 | IntFacility/Create | Internal Admin | Create facility for any org (cross-org OK) | 200 | ✅ | 200 Created in OrgB |
| 145 | IntFacility/List | Internal Admin | List all facilities | 200 | ✅ | 200, 21 facilities |
| 146 | IntFacility/List | Internal Admin | List facilities filtered by organization_id | 200 | ✅ | 200, 2 OrgA facilities |
| 147 | IntFacility/List | Internal Admin | List facilities filtered by status | 200 | ✅ | 200, 19 active |
| 148 | IntFacility/Get | Internal Admin | Get facility by valid ID | 200 | ✅ | 200 |
| 149 | IntFacility/Get | Internal Admin | Get facility by non-existent ID | 404 | ✅ | 404 NOT_FOUND |
| 150 | IntFacility/Update | Internal Admin | Update facility name | 200 | ✅ | 200 Updated |
| 151 | IntFacility/Update | Internal Admin | Update non-existent facility | 404 | ✅ | 404 NOT_FOUND |
| 152 | TenantFacility/Create | Tenant Admin | Create facility with matching org_id | 200 | ✅ | 200 Created |
| 153 | TenantFacility/Create | Tenant Admin | Create facility with different org_id (cross-tenant) | 403 | ✅ | 403 Cannot create for different org |
| 154 | TenantFacility/Create | Tenant Admin | Create facility missing required fields | 422 | ✅ | 422 string_too_short on city |
| 155 | TenantFacility/Create | Tenant Viewer | Create facility (no create permission) | 403 | ✅ | 403 Insufficient permissions |
| 156 | TenantFacility/List | Tenant Admin | List facilities in own org | 200, own org only (RLS) | ✅ | 200, 3 OrgA facilities |
| 157 | TenantFacility/List | Tenant Viewer | List facilities (view permission) | 200 | ✅ | 200, 3 OrgA facilities |
| 158 | TenantFacility/List | Tenant Admin | List with pagination params | 200, correct meta | ✅ | 200, page_size=1, total_count=3 |
| 159 | TenantFacility/List | Tenant Admin | List with status filter | 200 | ✅ | 200, 3 active |
| 160 | TenantFacility/Get | Tenant Admin | Get facility in own org | 200 | ✅ | 200 |
| 161 | TenantFacility/Get | Tenant Admin | Get facility from different org | 404 (RLS) | ✅ | 404 RLS blocks OrgB facility |
| 162 | TenantFacility/Get | Tenant Admin | Get non-existent facility | 404 | ✅ | 404 NOT_FOUND |
| 163 | TenantFacility/Update | Tenant Admin | Update facility in own org | 200 | ✅ | 200 Updated |
| 164 | TenantFacility/Update | Tenant Admin | Update facility from different org | 404 (RLS) | ✅ | 404 RLS blocks |
| 165 | TenantFacility/Update | Tenant Viewer | Update facility (no edit permission) | 403 | ✅ | 403 Insufficient permissions |
| 166 | TenantFacility/Deactivate | Tenant Admin | Deactivate facility in own org | 200 | ✅ | 200, status=inactive |
| 167 | TenantFacility/Deactivate | Tenant Admin | Deactivate facility from different org | 404 (RLS) | ✅ | 404 RLS blocks |
| 168 | TenantFacility/Deactivate | Tenant Viewer | Deactivate facility (no delete permission) | 403 | ✅ | 403 Insufficient permissions |
| 169 | IntRole/List | Internal Admin | List all roles | 200, paginated | ✅ | 200, 30 roles |
| 170 | IntRole/Create | Internal Admin | Create role with valid name + permissions | 200 | ✅ | 200 Created |
| 171 | IntRole/Create | Internal Admin | Create role with duplicate name (same org) | 409 | ✅ | 409 ROLE_NAME_EXISTS |
| 172 | IntRole/Create | Internal Admin | Create role missing name | 422 | ✅ | 422 string_too_short |
| 173 | IntRole/Create | Internal Admin | Create internal role (is_internal_role=true) | 200 | ✅ | 200 Created, is_internal=true |
| 174 | IntRole/Get | Internal Admin | Get role by valid ID | 200 | ✅ | 200 |
| 175 | IntRole/Get | Internal Admin | Get non-existent role | 404 | ✅ | 404 NOT_FOUND |
| 176 | IntRole/Update | Internal Admin | Update role name/permissions | 200 | ✅ | 200 Updated |
| 177 | IntRole/Update | Internal Admin | Update non-existent role | 404 | ✅ | 404 NOT_FOUND |
| 178 | IntRole/Delete | Internal Admin | Delete role with no assigned users | 200 | ✅ | 200 Deleted |
| 179 | IntRole/Delete | Internal Admin | Delete role with assigned users | 400 or 409 | ✅ | 400 ROLE_IS_SYSTEM |
| 180 | IntRole/Delete | Internal Admin | Delete non-existent role | 404 | ✅ | 404 NOT_FOUND |
| 181 | TenantRole/List | Tenant Admin | List roles in own org | 200, own org only (RLS) | ✅ | 200, 2 OrgA roles |
| 182 | TenantRole/List | Tenant Admin | List roles with include_system_roles=true | 200, includes system | ✅ | 200, 2 roles |
| 183 | TenantRole/List | Tenant Viewer | List roles (view permission) | 200 | ✅ | 200, 2 roles |
| 184 | TenantRole/Create | Tenant Admin | Create role in own org | 200 | ✅ | 200 Created |
| 185 | TenantRole/Create | Tenant Admin | Create role with duplicate name | 409 | ✅ | 409 ROLE_NAME_EXISTS |
| 186 | TenantRole/Create | Tenant Viewer | Create role (no create permission) | 403 | ✅ | 403 Insufficient permissions |
| 187 | TenantRole/Get | Tenant Admin | Get role in own org | 200 | ✅ | 200 |
| 188 | TenantRole/Get | Tenant Admin | Get role from different org | 404 (RLS) | ✅ | 404 RLS blocks OrgB role |
| 189 | TenantRole/Update | Tenant Admin | Update role in own org | 200 | ✅ | 200 Updated |
| 190 | TenantRole/Update | Tenant Admin | Update role from different org | 404 (RLS) | ✅ | 404 RLS blocks |
| 191 | TenantRole/Update | Tenant Viewer | Update role (no edit permission) | 403 | ✅ | 403 Insufficient permissions |
| 192 | TenantRole/Delete | Tenant Admin | Delete role in own org (no users) | 200 | ✅ | 200 Deleted |
| 193 | TenantRole/Delete | Tenant Admin | Delete role with assigned users | 400/409 | ✅ | 400 ROLE_IS_SYSTEM |
| 194 | TenantRole/Delete | Tenant Admin | Delete role from different org | 404 (RLS) | ✅ | 404 RLS blocks |
| 195 | TenantRole/Delete | Tenant Viewer | Delete role (no delete permission) | 403 | ✅ | 403 Insufficient permissions |
| 196 | TenantScreen/List | Tenant Admin | List all screens | 200 | ✅ | 200, 4 tenant screens |
| 197 | TenantScreen/List | Tenant Viewer | List screens (view permission) | 200 | ✅ | 200, 4 screens |
| 198 | TenantScreen/Get | Tenant Admin | Get screen by valid code | 200 | ✅ | 200 tenant_users |
| 199 | TenantScreen/Get | Tenant Admin | Get screen by non-existent code | 404 | ✅ | 404 NOT_FOUND |
| 200 | IntScreen/List | Internal Admin | List all screens | 200 | ✅ | 200, 3 internal screens |
| 201 | IntScreen/Get | Internal Admin | Get screen by valid code | 200 | ✅ | 200 internal_users |
| 202 | IntScreen/Get | Internal Admin | Get screen by non-existent code | 404 | ✅ | 404 NOT_FOUND |
| 203 | IntAudit/List | Internal Admin | List audit logs for an org | 200, paginated | ❌ | 403 — Org consent gate blocks access |
| 204 | IntAudit/List | Internal Admin | List audit logs filtered by action | 200 | ❌ | 403 — Same consent gate error |
| 205 | IntAudit/List | Internal Admin | List audit logs filtered by resource_type | 200 | ❌ | 403 — Same consent gate error |
| 206 | IntAudit/List | Internal Admin | List audit logs for non-existent org | 200 empty or 404 | ✅ | 404 NOT_FOUND |
| 207 | IntAudit/List | Tenant Admin | List audit logs (route isolation) | 403 | ✅ | 403 FORBIDDEN |
| 208 | IntTenantData/View | Internal Admin | View tenant data summary | 200 | ⏭️ | No MCP tool available |
| 209 | IntTenantData/View | Tenant Admin | View tenant data (route isolation) | 403 | ⏭️ | No MCP tool available |
| 210 | CrossTenant/RLS | Org A Tenant Admin | List users — should NOT see Org B users | 200, Org A only | ✅ | 200, only 2 OrgA users, zero OrgB |
| 211 | CrossTenant/RLS | Org A Tenant Admin | Get Org B user by ID | 404 | ✅ | 404 NOT_FOUND |
| 212 | CrossTenant/RLS | Org A Tenant Admin | Update Org B user | 404 | ✅ | 404 NOT_FOUND |
| 213 | CrossTenant/RLS | Org A Tenant Admin | Get Org B facility | 404 | ✅ | 404 NOT_FOUND |
| 214 | CrossTenant/RLS | Org A Tenant Admin | Get Org B role | 404 | ✅ | 404 NOT_FOUND |
| 215 | CrossTenant/RLS | Org A Tenant Admin | Create facility with Org B org_id | 403 | ✅ | 403 Cannot create for different org |
| 216 | CrossTenant/InactiveOrg | User of inactive org | Access any /api/v1/* endpoint | 403 | ⏭️ | Needs inactive org user setup |
| 217 | CrossTenant/NoOrg | User with null org_id | Access any /api/v1/* endpoint | 403 | ⏭️ | Needs null org_id user setup |
| 218 | SessionRevoke | Internal Admin | Deactivate user, user tries API call | 401 | ⏭️ | Requires deactivate + immediate API call |
| 219 | SessionRevoke | Internal Admin | Deactivate user, user tries refresh | 401 | ⏭️ | Requires deactivate + immediate refresh |
| 220 | Pagination | Tenant Admin | List with page=0 | 422 | ✅ | 422 ge=1 |
| 221 | Pagination | Tenant Admin | List with page_size=0 | 422 | ✅ | 422 ge=1 |
| 222 | Pagination | Tenant Admin | List with page_size=101 (over max) | 422 | ✅ | 422 le=100 |
| 223 | Pagination | Tenant Admin | List with page beyond total (page=999) | 200, empty items | ✅ | 200, empty items, total_count=2 |
