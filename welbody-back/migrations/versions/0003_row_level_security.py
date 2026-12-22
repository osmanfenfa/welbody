"""row-level security: database-enforced hospital isolation

Revision ID: 0003_row_level_security
Revises: 0002_auth_hardening

Every tenanted table only exposes rows whose hospital_id matches the transaction
setting app.hospital_id, which the app sets per request (app/db/tenant.py). With no
setting, nothing is visible. app.rls_bypass = 'on' lifts the restriction for the
few flows that run before the hospital is known (login, refresh, signup).

FORCE ROW LEVEL SECURITY makes the policies apply to the table owner too. Superusers
and roles with BYPASSRLS still skip them: run the app as a normal role (see README).

Data migrations that must touch every hospital's rows should run
    SET LOCAL app.rls_bypass = 'on';
first.

PostgreSQL only; on other databases this migration does nothing.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0003_row_level_security"
down_revision: Union[str, Sequence[str], None] = "0002_auth_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = (
    "appointments", "assignments", "audit_logs", "care_activities", "consultations",
    "departments", "drugs", "hospitals", "lab_requests", "lab_results", "patients",
    "prescriptions", "supplies", "triage", "users",
)

BYPASS = "current_setting('app.rls_bypass', true) = 'on'"
SAME_HOSPITAL = "hospital_id = current_setting('app.hospital_id', true)"
# refresh_tokens has no hospital_id: it belongs to whichever hospital its user does.
# The subquery on users is itself filtered by the users policy.
TOKEN_OF_SAME_HOSPITAL = "user_id IN (SELECT u.user_id FROM users u)"


def _enable(table: str, condition: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        f"USING ({BYPASS} OR {condition}) WITH CHECK ({BYPASS} OR {condition})"
    )


def _disable(table: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in TENANT_TABLES:
        _enable(table, SAME_HOSPITAL)
    _enable("refresh_tokens", TOKEN_OF_SAME_HOSPITAL)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    _disable("refresh_tokens")
    for table in TENANT_TABLES:
        _disable(table)
