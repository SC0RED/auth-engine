# Test Data Seeding Script Guide

**Purpose:** Automate creation of test data for manual testing scenarios

**Script:** `scripts/seed_test_data.py`

---

## What It Creates

### Organizations (3)
1. **Memorial Hospital System** - Multi-facility hospital (3 facilities)
2. **City General Hospital** - Single-facility hospital (1 facility)
3. **MedSupply Corp** - Vendor with 2 warehouses

### Facilities (6 total)
- Memorial Main Campus (Atlanta, GA)
- Memorial North Campus (Atlanta, GA)
- Memorial South Campus (Atlanta, GA)
- City General Hospital (Boston, MA)
- MedSupply East Warehouse (Newark, NJ)
- MedSupply West Warehouse (Los Angeles, CA)

### Users (11 total)
Each organization gets:
- 1 TENANT_ADMIN (full access to all facilities)
- 1 VIEWER (read-only access)
- 1-2 Custom role users (facility-restricted access)

### Roles
- System roles: TENANT_ADMIN, VIEWER (per organization)
- Custom role: "Nurse Manager" (Hospital A only)

---

## Prerequisites

### 1. Database Setup
```bash
# Run Alembic migrations first (creates schema + seed data)
cd /Users/srilakshmi/code/backend
uv run alembic upgrade head
```

**Required seed data from migrations:**
- ✅ Organization types (hospital, vendor, pharmacy, etc.)
- ✅ Screens (tenant_users, tenant_roles, tenant_facilities, etc.)

### 2. Environment Variables

Create `.env` file with:

```bash
# Database (required)
DATABASE_URL=postgresql+asyncpg://user:pass@host:port/dbname
# OR separate components:
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=app_dev
DATABASE_USER=app_user
DATABASE_PASSWORD=your_password

# AWS (required for Cognito user creation)
AWS_REGION=us-east-1
COGNITO_USER_POOL_ID=us-east-1_XXXXXXXXX

# AWS Credentials (one of these methods):
# Method 1: Environment variables
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...

# Method 2: AWS CLI profile
AWS_PROFILE=development

# Method 3: IAM role (if running on EC2/ECS)
# No credentials needed, uses instance role

# Environment
ENVIRONMENT=development
```

### 3. AWS Cognito Setup

**Option A: Full Cognito Access (Recommended)**
- AWS credentials with `cognito-idp:AdminCreateUser` permission
- Cognito User Pool ID from your environment

**Option B: Skip Cognito (Development Only)**
- Use `--skip-cognito` flag
- Script will use mock `cognito_sub` values
- **Manual step required**: Create users in Cognito manually later

### 4. Email Setup (for testing notifications)

**For testing environment:**
- Use SES sandbox mode
- Verify all test email addresses in SES first
- OR use email testing service (Mailtrap, SendGrid sandbox)

**Test emails used by script:**
- admin@memorial.example.com
- viewer@memorialhospitalsystem.example.com
- nurse@memorialhospitalsystem.example.com
- staff@memorialhospitalsystem.example.com
- admin@citygeneral.example.com
- viewer@citygeneralhospital.example.com
- admin@medsupply.example.com
- viewer@medsupplycorp.example.com

---

## Running the Script

### Basic Usage

```bash
cd /Users/srilakshmi/code/backend

# Seed development environment (with Cognito)
AWS_PROFILE=development uv run python scripts/seed_test_data.py --environment development

# Seed testing environment
AWS_PROFILE=development uv run python scripts/seed_test_data.py --environment testing

# Skip Cognito user creation (development only)
AWS_PROFILE=development uv run python scripts/seed_test_data.py --environment development --skip-cognito
```

### Expected Output

```
🌱 Starting test data seeding...
Environment: development
Database: app_dev

✅ Master data loaded

Creating Hospital A (Multi-facility)...
✅ Created Hospital A:
   - Organization: Memorial Hospital System
   - Facilities: 3
   - Roles: 3 (TENANT_ADMIN, VIEWER, Nurse Manager)
   - Users: 4

Creating Hospital B (Single-facility)...
✅ Created Hospital B:
   - Organization: City General Hospital
   - Facilities: 1
   - Roles: 2 (TENANT_ADMIN, VIEWER)
   - Users: 2

Creating Vendor A...
✅ Created Vendor A:
   - Organization: MedSupply Corp
   - Facilities: 2
   - Roles: 2 (TENANT_ADMIN, VIEWER)
   - Users: 2

🎉 Test data seeding complete!

============================================================
CREATED TEST DATA SUMMARY
============================================================

[Detailed summary with IDs, emails, passwords...]
```

### Successful Run Indicators

✅ No errors during execution
✅ All organizations created
✅ All facilities have geocoded coordinates
✅ All users created in both Cognito and PostgreSQL
✅ Summary displays usernames, emails, and temporary passwords

---

## Manual Steps Required

### 1. Verify Cognito Users (If Not Skipped)

```bash
# Check Cognito User Pool via AWS CLI
AWS_PROFILE=development aws cognito-idp list-users \
  --user-pool-id us-east-1_XXXXXXXXX \
  --region us-east-1

# Or check AWS Console
# Services > Cognito > User Pools > [Your Pool] > Users
```

**Expected:** All 11 users listed with:
- Status: FORCE_CHANGE_PASSWORD
- Email verified: true

### 2. Test User Login

Try logging in with any created user:

```bash
# Example credentials (from script output)
Username: admin.memorialhospitalsystem
Password: TempPass123!
```

**Expected:**
- Login succeeds
- User is prompted to change password
- After password change, login works normally

### 3. Verify Database Records

```sql
-- Check organizations
SELECT id, name, tenant_type FROM organizations;

-- Check facilities
SELECT id, name, organization_id, is_geocoded
FROM facilities;

-- Check users
SELECT id, username, email, organization_id, role_id, status
FROM users;

-- Check roles
SELECT id, name, organization_id, is_system_role
FROM roles;

-- Check role permissions
SELECT r.name, s.code, rp.can_view, rp.can_create, rp.can_edit, rp.can_delete
FROM role_permissions rp
JOIN roles r ON rp.role_id = r.id
JOIN screens s ON rp.screen_id = s.id
ORDER BY r.name, s.code;
```

### 4. Verify Email Setup (If Testing Notifications)

Check that welcome emails are sent (if email listener is active):
- Memorial Hospital admin should receive welcome email
- Check SES sending logs in AWS Console
- Or check test email service inbox (Mailtrap, etc.)

---

## Troubleshooting

### Error: "No organization types found"

**Problem:** Seed migrations haven't run

**Solution:**
```bash
uv run alembic upgrade head
```

### Error: "COGNITO_USER_POOL_ID environment variable is required"

**Problem:** Missing Cognito configuration

**Solution:** Add to `.env`:
```bash
COGNITO_USER_POOL_ID=us-east-1_XXXXXXXXX
```

Or skip Cognito:
```bash
AWS_PROFILE=development uv run python scripts/seed_test_data.py --environment development --skip-cognito
```

### Warning: "Could not create Cognito user"

**Problem:** AWS credentials not configured or insufficient permissions

**Solutions:**
1. Configure AWS credentials:
   ```bash
   aws configure --profile development
   ```

2. Check IAM permissions:
   - Required: `cognito-idp:AdminCreateUser`

3. Skip Cognito for now:
   ```bash
   --skip-cognito
   ```

### Error: "psycopg2.errors.ForeignKeyViolation"

**Problem:** Seed data (organization types, screens) not present

**Solution:**
```bash
# Check if seed migrations exist
uv run alembic history

# Should show migration with seed data
# If not, run the complete migration
uv run alembic upgrade head
```

### Error: "IntegrityError: duplicate key value"

**Problem:** Script has been run before

**Solutions:**
1. **Recommended:** Clear test data first:
   ```sql
   -- Delete in reverse order (respecting foreign keys)
   DELETE FROM role_permissions WHERE role_id IN (
     SELECT id FROM roles WHERE is_system_role = true
   );
   DELETE FROM users WHERE organization_id IN (
     SELECT id FROM organizations WHERE name LIKE '%Memorial%'
     OR name LIKE '%City General%'
     OR name LIKE '%MedSupply%'
   );
   DELETE FROM roles WHERE organization_id IN (
     SELECT id FROM organizations WHERE name LIKE '%Memorial%'
     OR name LIKE '%City General%'
     OR name LIKE '%MedSupply%'
   );
   DELETE FROM facilities WHERE organization_id IN (
     SELECT id FROM organizations WHERE name LIKE '%Memorial%'
     OR name LIKE '%City General%'
     OR name LIKE '%MedSupply%'
   );
   DELETE FROM organizations WHERE name LIKE '%Memorial%'
     OR name LIKE '%City General%'
     OR name LIKE '%MedSupply%';
   ```

2. **Alternative:** Modify script to use different org names

---

## Using the Test Data

### Login Credentials

All users have the same temporary password: **TempPass123!**

#### Hospital A - Memorial Hospital System

| Username | Email | Role | Facilities |
|----------|-------|------|------------|
| admin.memorialhospitalsystem | admin@memorial.example.com | TENANT_ADMIN | All (3) |
| viewer.memorialhospitalsystem | viewer@memorialhospitalsystem.example.com | VIEWER | All (3) |
| nurse.memorialhospitalsystem | nurse@memorialhospitalsystem.example.com | Nurse Manager | Main, North only |
| staff.memorialhospitalsystem | staff@memorialhospitalsystem.example.com | Nurse Manager | Main only |

#### Hospital B - City General Hospital

| Username | Email | Role | Facilities |
|----------|-------|------|------------|
| admin.citygeneralhospital | admin@citygeneral.example.com | TENANT_ADMIN | All (1) |
| viewer.citygeneralhospital | viewer@citygeneralhospital.example.com | VIEWER | All (1) |

#### Vendor A - MedSupply Corp

| Username | Email | Role | Facilities |
|----------|-------|------|------------|
| admin.medsupplycorp | admin@medsupply.example.com | TENANT_ADMIN | All (2) |
| viewer.medsupplycorp | viewer@medsupplycorp.example.com | VIEWER | All (2) |

### Test Scenarios Enabled

With this data, you can test:

✅ **Multi-facility organization** (Hospital A)
✅ **Single-facility organization** (Hospital B)
✅ **Vendor organization** (different org type)
✅ **Full admin access** (TENANT_ADMIN users)
✅ **Read-only access** (VIEWER users)
✅ **Custom role with specific permissions** (Nurse Manager)
✅ **Facility-restricted access** (nurse and staff users)
✅ **Multi-tenant isolation** (switch between orgs, verify data separation)
✅ **Consent-gated internal admin access** (Hospital B has consent, Hospital A doesn't)
✅ **Geographic data** (all facilities have lat/long for mapping)

---

## Cleanup (Reset Test Data)

To remove all test data and start fresh:

```bash
# Option 1: SQL script (see IntegrityError solution above)

# Option 2: Drop and recreate database (nuclear option)
dropdb app_dev
createdb app_dev
uv run alembic upgrade head
AWS_PROFILE=development uv run python scripts/seed_test_data.py --environment development
```

---

## Security Notes

⚠️ **This script is for testing/development environments ONLY**

- Uses weak temporary passwords (TempPass123!)
- Suppresses Cognito welcome emails
- May use mock cognito_sub values
- Creates predictable usernames and emails

**DO NOT USE IN PRODUCTION**

---

## Summary

✅ **Automates:** Organization, facility, role, and user creation
✅ **Creates:** 3 organizations, 6 facilities, 11 users
✅ **Enables:** Comprehensive manual testing scenarios
⚠️ **Requires:** Database access, AWS credentials (optional)
⚠️ **Manual Steps:** Verify Cognito users, test logins

**Total Setup Time:** 5-10 minutes (including prerequisites)

**Time Saved vs Manual Creation:** 2-3 hours
