"""Super Admin: hospital approval and status, features switched off per hospital, and database
rules that let that account manage hospitals without being able to read patient data

Revision ID: 0011_super_admin
Revises: 0010_training_modules

Hospitals that already exist stay as they are: active (or deactivated if they were not active).

PostgreSQL: a request by the Super Admin sets app.platform = 'on' instead of a hospital. Only the
policies below look at it, so every other table (patients, records, results...) shows it no rows.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0011_super_admin'
down_revision: Union[str, Sequence[str], None] = '0010_training_modules'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PLATFORM = "current_setting('app.platform', true) = 'on'"
OWN_EVENTS = "event_type LIKE 'PLATFORM#_%' ESCAPE '#'"
SIGN_INS = "event_type IN ('LOGIN', 'ADMIN_LOGIN', 'BADGE_LOGIN')"

COLUMNS = [
    sa.Column('status', sa.String(20), server_default='active', nullable=False),
    sa.Column('status_reason', sa.String(500), nullable=True),
    sa.Column('status_changed_at', sa.DateTime(), nullable=True),
    sa.Column('status_changed_by', sa.String(200), nullable=True),
    sa.Column('disabled_features', sa.String(500), server_default='', nullable=False),
]
POLICIES = [
    ("hospitals", "platform_read", f"FOR SELECT USING ({PLATFORM})"),
    ("hospitals", "platform_update", f"FOR UPDATE USING ({PLATFORM}) WITH CHECK ({PLATFORM})"),
    ("users", "platform_read", f"FOR SELECT USING ({PLATFORM})"),
    # Its own actions, and sign-in times. Not who opened which patient.
    ("audit_logs", "platform_read", f"FOR SELECT USING ({PLATFORM} AND ({OWN_EVENTS} OR {SIGN_INS}))"),
    ("audit_logs", "platform_write", f"FOR INSERT WITH CHECK ({PLATFORM} AND {OWN_EVENTS})"),
    # Sessions are protected through a lookup on users (migration 0003), which the Super Admin can
    # now read. Restrictive: it overrules that, so no hospital's sessions are visible.
    ("refresh_tokens", "platform_hidden", "AS RESTRICTIVE USING (current_setting('app.platform', true) "
     "IS DISTINCT FROM 'on' OR current_setting('app.rls_bypass', true) = 'on')"),
]


def upgrade() -> None:
    bind = op.get_bind()
    postgres = bind.dialect.name == "postgresql"
    for col in COLUMNS:
        op.add_column('hospitals', col.copy())
    op.create_index(op.f('ix_hospitals_status'), 'hospitals', ['status'], unique=False)
    if postgres:
        bind.execute(sa.text("SELECT set_config('app.rls_bypass', 'on', true)"))
    bind.execute(sa.text("UPDATE hospitals SET status = 'deactivated' WHERE is_active = :off"), {"off": False})
    if postgres:
        for table, name, rule in POLICIES:
            op.execute(f"CREATE POLICY {name} ON {table} {rule}")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table, name, _ in POLICIES:
            op.execute(f"DROP POLICY IF EXISTS {name} ON {table}")
    op.drop_index(op.f('ix_hospitals_status'), table_name='hospitals')
    for col in reversed(COLUMNS):
        op.drop_column('hospitals', col.name)
