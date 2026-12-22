# Welbody Backend

FastAPI backend for the Welbody multi-hospital clinical system: triage, doctors, nursing, laboratory, pharmacy, inventory, appointments and administration.

## Quickstart

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1    macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env          # then set DATABASE_URL and JWT_SECRET_KEY
alembic upgrade head          # creates / updates the schema (run as the database owner)
uvicorn app.main:app --reload --port 8000
```

The server **refuses to start** if `JWT_SECRET_KEY` is missing or weak (under 32 characters), or if the database is not at the latest migration. Generate a secret with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

All settings are documented in [.env.example](.env.example).

## Database migrations

Alembic owns the schema. The app never creates or alters tables on its own.

- New database: `alembic upgrade head`
- After changing a model: `alembic revision --autogenerate -m "what changed"`, review the file, then `alembic upgrade head`

**Upgrading a database created before December 2026** (when tables were created on startup):

```bash
alembic stamp --purge 0001_baseline   # mark the existing tables as the baseline
alembic upgrade head                  # apply the new auth/audit changes
```

Back up the database first. If your existing schema differs from the models, `alembic check` will report it.

## Row-level security

On PostgreSQL, every table with a `hospital_id` (plus `refresh_tokens`, through its user) has a policy that hides rows from other hospitals and refuses writes into them. Migration `0003_row_level_security` adds the policies. This is a second line of defence: if code ever forgets a hospital filter, the database still returns only the caller's hospital.

How it works:
- After authentication, [app/db/tenant.py](app/db/tenant.py) records the caller's hospital on the session and sets `app.hospital_id` at the start of every transaction. The setting is transaction-local, so it never carries over to another request through the connection pool.
- With no hospital set, the policies match nothing, so a missing context fails closed.
- Login, token refresh, logout, signup and global ID numbering run inside `system_access(db)`, because they happen before the hospital is known or must see IDs across hospitals. Keep any new use of it as small as these.

**RLS only applies if the API does not connect as a superuser or a role with BYPASSRLS.** Use two roles:

| Role | Used by | Connection string |
|---|---|---|
| Owner (e.g. `postgres`) | `alembic upgrade head` | your existing owner URL |
| `welbody_app` (restricted) | the API (`DATABASE_URL`) | `postgresql://welbody_app:<password>@host:5432/<db>` |

Create the restricted role once, as the owner:

```bash
psql "$OWNER_DATABASE_URL" -v app_password="'a-strong-password'" -f scripts/create_app_role.sql
```

With `ENVIRONMENT=production` the API refuses to start if its role bypasses RLS; in development it logs a warning.

Limits:
- RLS protects against application bugs, such as a missing filter. It does not protect against someone who can run arbitrary SQL as the app role, who could set the same session variable.
- Superusers, and anyone with direct database access as the owner, see everything.
- Data migrations that must touch all hospitals need `SET LOCAL app.rls_bypass = 'on';` first.

## Tests

```bash
pytest
```

Tests run against a temporary SQLite database built by the real migrations by default.

To run them on PostgreSQL with row-level security enforced, point `TEST_DATABASE_URL` at an **empty, disposable** database, using an owner or superuser URL. The suite drops and recreates the schema there and runs the app as a restricted role:

```bash
TEST_DATABASE_URL=postgresql://postgres:pw@localhost:5432/welbody_test pytest
```

CI (`.github/workflows/ci.yml`) runs both, and runs the migrations up, down and up again on PostgreSQL.

## Security model

- **Sessions**: 15-minute access token (Bearer header, kept in memory by the frontend) plus a 7-day refresh token in an httpOnly cookie scoped to `/auth`. Refresh tokens are stored server-side and rotated on every use; replaying an old one revokes the whole login. `POST /auth/logout` revokes it.
- **Immediate effect**: every request re-reads the user, so deactivation and role changes apply at once. Password, role and deactivation changes also revoke the user's refresh tokens.
- **Brute force**: an account locks for 15 minutes after 5 wrong passwords (configurable).
- **Authorization**: each endpoint requires a named permission (`require_permission("prescription.create")`). The role→permission map in [app/core/security.py](app/core/security.py) is the single source of truth. A test fails if a permission is declared but never enforced, or the reverse.
- **ADMIN is not a clinical role**. It manages staff, departments, inventory, appointments and the audit log, but cannot read clinical records, prescribe or dispense.
- **Tenant isolation, two layers**: every query filters by the caller's `hospital_id`, and PostgreSQL row-level security enforces the same rule inside the database (below).
- **Audit**: logins, staff changes, inventory changes and dispensing are logged. So is every request to a patient-data endpoint (`PHI_ACCESS` / `PHI_CHANGE`), with user, path, status code and IP.
- **Errors and headers**: unhandled errors return a generic 500 with a `request_id`; details go only to the JSON logs. Responses carry `Cache-Control: no-store`, `X-Frame-Options: DENY` and `nosniff`, plus HSTS in production.

## Production checklist

- `ENVIRONMENT=production` (secure cookies, HSTS, docs off)
- Serve over HTTPS. If the frontend is on another site, set `COOKIE_SAMESITE=none` and list it in `ALLOWED_ORIGINS`.
- Enable encryption at rest and backups on the PostgreSQL server.
- Ship stdout (JSON lines) to your log platform.

## Structure

- `app/api/`: routers, one per department
- `app/services/`: business logic
- `app/models/`, `app/schemas/`: SQLAlchemy models, Pydantic schemas
- `app/core/`: config, logging, auth dependencies, permissions
- `migrations/`: Alembic
- `tests/`: pytest suite
