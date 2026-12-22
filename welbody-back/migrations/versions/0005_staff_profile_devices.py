"""staff contact details and photo, trusted devices for ID-card sign-in

Revision ID: 0005_staff_profile_devices
Revises: 0004_catalog_feedback_badges

- users.phone / users.address / users.photo_updated_at: printed on the staff ID card.
- staff_photos: the staff photo (re-encoded JPEG), one per user.
- trusted_devices: browsers where a staff member has signed in with their password.
  ID-card sign-in on any other browser asks for the password once.

On PostgreSQL the new tables get the same row-level security as migration 0003.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_staff_profile_devices"
down_revision: Union[str, Sequence[str], None] = "0004_catalog_feedback_badges"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BYPASS = "current_setting('app.rls_bypass', true) = 'on'"
SAME_HOSPITAL = "hospital_id = current_setting('app.hospital_id', true)"
NEW_TABLES = ("staff_photos", "trusted_devices")


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("phone", sa.String(length=50), nullable=True))
        batch.add_column(sa.Column("address", sa.Text(), nullable=True))
        batch.add_column(sa.Column("photo_updated_at", sa.DateTime(), nullable=True))

    op.create_table(
        "staff_photos",
        sa.Column("user_id", sa.String(length=50), nullable=False),
        sa.Column("hospital_id", sa.String(length=50), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("mime_type", sa.String(length=30), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_index(op.f("ix_staff_photos_hospital_id"), "staff_photos", ["hospital_id"], unique=False)

    op.create_table(
        "trusted_devices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("device_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=50), nullable=False),
        sa.Column("hospital_id", sa.String(length=50), nullable=False),
        sa.Column("user_agent", sa.String(length=200), nullable=True),
        sa.Column("trusted_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("device_hash", "user_id", name="uq_trusted_devices_device_user"),
    )
    op.create_index(op.f("ix_trusted_devices_device_hash"), "trusted_devices", ["device_hash"], unique=False)
    op.create_index(op.f("ix_trusted_devices_hospital_id"), "trusted_devices", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_trusted_devices_id"), "trusted_devices", ["id"], unique=False)
    op.create_index(op.f("ix_trusted_devices_user_id"), "trusted_devices", ["user_id"], unique=False)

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
              END IF;
            END $$;
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in NEW_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.drop_index(op.f("ix_trusted_devices_user_id"), table_name="trusted_devices")
    op.drop_index(op.f("ix_trusted_devices_id"), table_name="trusted_devices")
    op.drop_index(op.f("ix_trusted_devices_hospital_id"), table_name="trusted_devices")
    op.drop_index(op.f("ix_trusted_devices_device_hash"), table_name="trusted_devices")
    op.drop_table("trusted_devices")
    op.drop_index(op.f("ix_staff_photos_hospital_id"), table_name="staff_photos")
    op.drop_table("staff_photos")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("photo_updated_at")
        batch.drop_column("address")
        batch.drop_column("phone")
