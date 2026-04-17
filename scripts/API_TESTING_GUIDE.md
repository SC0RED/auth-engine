# API Testing Guide - List Users Endpoint

This guide shows how to call the list users endpoint as `admin@app.test` (internal admin).

---

## Prerequisites

### 1. Backend Server Running

```bash
cd /Users/srilakshmi/code/backend

# Start the backend server
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Internal Admin User Exists

The `admin@app.test` user must exist in:
- ✅ **Cognito User Pool** (with password)
- ✅ **PostgreSQL database** (in `users` table)

**Check if user exists:**
```sql
SELECT id, email, username, is_internal, status
FROM users
WHERE email = 'admin@app.test';
```

**If user doesn't exist**, it should have been created by the seed migration (`0005_seed_super_admin.py`). Check:
```bash
uv run alembic history
# Should show migration for super admin
```

---

## Option 1: Python Script (Recommended)

**File:** `scripts/test_list_users.py`

```bash
cd /Users/srilakshmi/code/backend

# Basic usage (assumes backend on localhost:8000)
uv run python scripts/test_list_users.py

# Custom configuration
uv run python scripts/test_list_users.py \
  --base-url http://localhost:8000 \
  --email admin@app.test \
  --password AdminPass123! \
  --endpoint /internal/v1/users
```

**What it does:**
1. ✅ Authenticates as internal admin
2. ✅ Gets JWT access token
3. ✅ Calls list users endpoint
4. ✅ Pretty prints results
5. ✅ Saves output to `list_users_output.json`

**Expected Output:**
```
============================================================
LIST USERS API TEST
============================================================
Base URL: http://localhost:8000
Email: admin@app.test
Endpoint: /internal/v1/users
============================================================

Step 1: Authenticating...
✅ Login successful
User: admin@app.test
Token received: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOi...

Step 2: Fetching users...
============================================================
RESULTS
============================================================
Total users: 12

Users:
------------------------------------------------------------
1. App Admin (admin@app.test)
   Username: admin.app
   Organization: None (internal)
   Role ID: <uuid>
   Status: active
   Is Internal: True
   Is Active: True

2. Memorial Hospital Admin (admin@memorial.example.com)
   Username: admin.memorialhospitalsystem
   Organization: <uuid>
   Role ID: <uuid>
   Status: active
   Is Internal: False
   Is Active: True

[... more users ...]

💾 Full response saved to: scripts/list_users_output.json
```

---

## Option 2: Shell Script (Bash/curl)

**File:** `scripts/test_list_users.sh`

```bash
cd /Users/srilakshmi/code/backend

# Make executable
chmod +x scripts/test_list_users.sh

# Run
./scripts/test_list_users.sh

# Or with custom config
BASE_URL=http://localhost:8000 \
EMAIL=admin@app.test \
PASSWORD=AdminPass123! \
./scripts/test_list_users.sh
```

---

## Option 3: Manual curl Commands

### Step 1: Login to get JWT token

```bash
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@app.test",
    "password": "AdminPass123!"
  }' | jq .
```

**Save the access token from the response:**
```json
{
  "success": true,
  "data": {
    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "token_type": "bearer",
    "user": { ... }
  }
}
```

### Step 2: Call list users endpoint

```bash
# Replace <YOUR_TOKEN> with the access_token from Step 1
curl -X GET http://localhost:8000/internal/v1/users \
  -H "Authorization: Bearer <YOUR_TOKEN>" \
  -H "Content-Type: application/json" | jq .
```

---

## Option 4: One-Liner (Quick Test)

```bash
# Login and list users in one command
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@app.test","password":"AdminPass123!"}' \
  | jq -r '.data.access_token') && \
curl -X GET http://localhost:8000/internal/v1/users \
  -H "Authorization: Bearer $TOKEN" | jq .
```

---

## Expected Response Format

```json
{
  "success": true,
  "data": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "username": "admin.app",
      "email": "admin@app.test",
      "name": "App Admin",
      "title": null,
      "organization_id": null,
      "role_id": "550e8400-e29b-41d4-a716-446655440001",
      "facility_access": null,
      "status": "active",
      "is_active": true,
      "is_internal": true,
      "force_password_change": false,
      "is_default_admin": false,
      "last_login_at": "2026-02-20T10:30:00Z",
      "created_at": "2026-02-20T08:00:00Z",
      "updated_at": "2026-02-20T10:30:00Z"
    },
    {
      "id": "550e8400-e29b-41d4-a716-446655440002",
      "username": "admin.memorialhospitalsystem",
      "email": "admin@memorial.example.com",
      "name": "Memorial Hospital Admin",
      "title": "Chief Administrator",
      "organization_id": "550e8400-e29b-41d4-a716-446655440010",
      "role_id": "550e8400-e29b-41d4-a716-446655440011",
      "facility_access": [],
      "status": "active",
      "is_active": true,
      "is_internal": false,
      "force_password_change": true,
      "is_default_admin": true,
      "last_login_at": null,
      "created_at": "2026-02-20T09:00:00Z",
      "updated_at": "2026-02-20T09:00:00Z"
    }
  ],
  "meta": {
    "total": 12,
    "page": 1,
    "per_page": 50
  }
}
```

---

## Understanding the Response

### Internal Admin User
- `is_internal: true` - App employee
- `organization_id: null` - Not tied to any tenant
- Can see **all users** across all organizations

### Tenant User
- `is_internal: false` - Tenant employee
- `organization_id: <uuid>` - Belongs to specific organization
- `facility_access: []` or `[uuid1, uuid2]` - Facility restrictions

---

## Troubleshooting

### Error: "Connection refused"

**Problem:** Backend server not running

**Solution:**
```bash
cd /Users/srilakshmi/code/backend
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

---

### Error: "Invalid credentials" or "User not found"

**Problem:** Internal admin user doesn't exist

**Solution:** Check if seed migration ran:
```bash
# List migrations
uv run alembic history

# Run migrations
uv run alembic upgrade head
```

Or create the user manually:
```python
# Connect to database and create internal admin
# See seed migration 0005 for reference
```

---

### Error: "401 Unauthorized"

**Problem:** JWT token expired or invalid

**Solution:** Login again to get a new token

---

### Error: "403 Forbidden"

**Problem:** User doesn't have permission to access endpoint

**Solution:** Verify user has `is_internal: true` flag:
```sql
SELECT is_internal FROM users WHERE email = 'admin@app.test';
-- Should return true
```

---

### Error: "No users returned" (empty array)

**Problem:** No users in database

**Solution:** Run the test data seeding script:
```bash
uv run python scripts/seed_test_data.py --environment development
```

---

## Alternative Endpoints

Depending on the user type, different endpoints are available:

### Internal Admin Endpoints
```bash
# List all users (cross-tenant)
GET /internal/v1/users

# List all organizations
GET /internal/v1/organizations

# List all facilities
GET /internal/v1/facilities

# List specific tenant's users (consent-gated)
GET /internal/v1/tenant/{org_id}/users
```

### Tenant Admin Endpoints
```bash
# List users in own organization only
GET /api/v1/users

# List facilities in own organization only
GET /api/v1/facilities

# List roles in own organization only
GET /api/v1/roles
```

---

## Testing with Different Users

### Internal Admin (cross-tenant access)
```bash
uv run python scripts/test_list_users.py \
  --email admin@app.test \
  --password AdminPass123! \
  --endpoint /internal/v1/users
```

### Tenant Admin (single-tenant access)
```bash
uv run python scripts/test_list_users.py \
  --email admin@memorial.example.com \
  --password TempPass123! \
  --endpoint /api/v1/users
```

**Note:** Tenant endpoint will only return users from Memorial Hospital System, not all users.

---

## Using Postman

1. **Create a new request**
   - Method: POST
   - URL: `http://localhost:8000/auth/login`
   - Body (JSON):
     ```json
     {
       "email": "admin@app.test",
       "password": "AdminPass123!"
     }
     ```

2. **Save the access_token** from response

3. **Create list users request**
   - Method: GET
   - URL: `http://localhost:8000/internal/v1/users`
   - Headers:
     ```
     Authorization: Bearer <YOUR_TOKEN>
     Content-Type: application/json
     ```

4. **Send request** and view results

---

## Quick Reference

```bash
# Start backend
uv run uvicorn src.main:app --reload --port 8000

# Test with Python script
uv run python scripts/test_list_users.py

# Test with shell script
./scripts/test_list_users.sh

# Test with curl one-liner
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@app.test","password":"AdminPass123!"}' \
  | jq -r '.data.access_token') && \
curl -X GET http://localhost:8000/internal/v1/users \
  -H "Authorization: Bearer $TOKEN" | jq .
```

---

**Created:** 2026-02-20
**Purpose:** Testing internal admin API access
**Status:** Ready to use
