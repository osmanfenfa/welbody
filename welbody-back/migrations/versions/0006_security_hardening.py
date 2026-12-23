"""admin two-step sign-in, emergency access, security alerts, offline-sync keys,
append-only audit log, field-level encryption

Revision ID: 0006_security_hardening
Revises: 0005_staff_profile_devices

- users.mfa_*: authenticator-app sign-in for admins.
- audit_logs.patient_id: whose record a request read or changed.
- break_glass_access: a doctor's emergency access to a patient outside their care team.
- security_alerts: alerts from app/services/monitor_service.py.
- idempotency_keys: stored replies, so a request resent by an offline device is applied once.
- PostgreSQL: audit_logs becomes append-only. A trigger refuses UPDATE, DELETE and TRUNCATE
  for every role (owner included), and the app role loses those privileges.
- Existing clinical text (app/core/encrypted_fields.py) is encrypted with FIELD_ENCRYPTION_KEYS.
  Run this migration with the same FIELD_ENCRYPTION_KEYS the API uses.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.core import crypto
from app.core.encrypted_fields import ENCRYPTED_COLUMNS

revision: str = "0006_security_hardening"
down_revision: Union[str, Sequence[str], None] = "0005_staff_profile_devices"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BYPASS = "current_setting('app.rls_bypass', true) = 'on'"
SAME_HOSPITAL = "hospital_id = current_setting('app.hospital_id', true)"
NEW_TABLES = ("break_glass_access", "security_alerts", "idempotency_keys")


def _transform_rows(fn) -> None:
    """Rewrite every encrypted column with fn (encrypt or decrypt), in batches."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(sa.text("SET LOCAL app.rls_bypass = 'on'"))
    columns = {**ENCRYPTED_COLUMNS, "users": ("mfa_secret",)}
    for table, cols in columns.items():
        rows = bind.execute(sa.text(f"SELECT id, {', '.join(cols)} FROM {table}")).mappings().all()
        for row in rows:
            changed = {c: fn(row[c]) for c in cols if row[c] is not None and fn(row[c]) != row[c]}
            if changed:
                sets = ", ".join(f"{c} = :{c}" for c in changed)
                bind.execute(sa.text(f"UPDATE {table} SET {sets} WHERE id = :id"), {**changed, "id": row["id"]})


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("mfa_secret", sa.Text(), nullable=True))
        batch.add_column(sa.Column("mfa_enabled_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("mfa_recovery_codes", sa.Text(), nullable=True))
        batch.add_column(sa.Column("mfa_last_step", sa.Integer(), nullable=True))

    with op.batch_alter_table("audit_logs") as batch:
        batch.add_column(sa.Column("patient_id", sa.String(length=50), nullable=True))
    op.create_index(op.f("ix_audit_logs_patient_id"), "audit_logs", ["patient_id"], unique=False)

    op.create_table(
        "break_glass_access",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("hospital_id", sa.String(length=50), nullable=False),
        sa.Column("user_id", sa.String(length=50), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.String(length=50), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("reviewed_by", sa.String(length=100), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.patient_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("hospital_id", "id", "patient_id", "user_id"):
        op.create_index(op.f(f"ix_break_glass_access_{col}"), "break_glass_access", [col], unique=False)

    op.create_table(
        "security_alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("hospital_id", sa.String(length=50), nullable=True),
        sa.Column("kind", sa.String(length=50), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("message", sa.String(length=300), nullable=False),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
        sa.Column("acknowledged_by", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("created_at", "hospital_id", "id", "kind"):
        op.create_index(op.f(f"ix_security_alerts_{col}"), "security_alerts", [col], unique=False)

    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("hospital_id", sa.String(length=50), nullable=False),
        sa.Column("user_id", sa.String(length=50), nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response_body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),
    )
    for col in ("created_at", "hospital_id", "id", "user_id"):
        op.create_index(op.f(f"ix_idempotency_keys_{col}"), "idempotency_keys", [col], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        for table in NEW_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(
                f"CREATE POLICY tenant_isolation ON {table} "
                f"USING ({BYPASS} OR {SAME_HOSPITAL}) WITH CHECK ({BYPASS} OR {SAME_HOSPITAL})"
            )
        tables = ", ".join(NEW_TABLES)
        op.execute(f"""
            DO $$ BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'welbody_app') THEN
                EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON {tables} TO welbody_app';
                EXECUTE 'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO welbody_app';
                EXECUTE 'REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM welbody_app';
              END IF;
            END $$;
        """)
        # Append-only audit log: refused for every role, the table owner included.
        op.execute("""
            CREATE OR REPLACE FUNCTION audit_logs_append_only() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
              RAISE EXCEPTION 'audit_logs is append-only: % is not allowed', TG_OP
                USING ERRCODE = 'insufficient_privilege';
            END $$;
        """)
        op.execute("""
            CREATE TRIGGER audit_logs_no_change BEFORE UPDATE OR DELETE ON audit_logs
            FOR EACH ROW EXECUTE FUNCTION audit_logs_append_only()
        """)
        op.execute("""
            CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs
            FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_append_only()
        """)

    _transform_rows(crypto.encrypt)


def downgrade() -> None:
    _transform_rows(crypto.decrypt)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit_logs")
        op.execute("DROP TRIGGER IF EXISTS audit_logs_no_change ON audit_logs")
        op.execute("DROP FUNCTION IF EXISTS audit_logs_append_only()")
        op.execute("""
            DO $$ BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'welbody_app') THEN
                EXECUTE 'GRANT UPDATE, DELETE ON audit_logs TO welbody_app';
              END IF;
            END $$;
        """)
        for table in NEW_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    for table, cols in (
        ("idempotency_keys", ("created_at", "hospital_id", "id", "user_id")),
        ("security_alerts", ("created_at", "hospital_id", "id", "kind")),
        ("break_glass_access", ("hospital_id", "id", "patient_id", "user_id")),
    ):
        for col in cols:
            op.drop_index(op.f(f"ix_{table}_{col}"), table_name=table)
        op.drop_table(table)
    op.drop_index(op.f("ix_audit_logs_patient_id"), table_name="audit_logs")
    with op.batch_alter_table("audit_logs") as batch:
        batch.drop_column("patient_id")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("mfa_last_step")
        batch.drop_column("mfa_recovery_codes")
        batch.drop_column("mfa_enabled_at")
        batch.drop_column("mfa_secret")
