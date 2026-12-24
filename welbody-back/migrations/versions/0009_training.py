"""training courses (documents, videos, pictures, links; enrolments and progress; the link
from a finished course to the Training record), the record of text messages sent, and the
devices that receive alerts while the app is closed (Web Push)

Revision ID: 0009_training
Revises: 0008_operations

PostgreSQL: every new table gets the same hospital isolation (row-level security).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0009_training'
down_revision: Union[str, Sequence[str], None] = '0008_operations'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BYPASS = "current_setting('app.rls_bypass', true) = 'on'"
SAME_HOSPITAL = "hospital_id = current_setting('app.hospital_id', true)"
NEW_TABLES = ("training_courses", "training_materials", "training_enrolments", "training_progress", "sms_messages", "push_subscriptions")


def _hospital_column() -> sa.Column:
    return sa.Column('hospital_id', sa.String(length=50),
                     sa.ForeignKey('hospitals.hospital_id', ondelete='CASCADE'), nullable=False)


def _indexes(table: str, *columns: str, unique: tuple[str, ...] = ()) -> None:
    for col in columns:
        op.create_index(op.f(f'ix_{table}_{col}'), table, [col], unique=col in unique)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'training_courses',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('course_id', sa.String(length=50), nullable=False),
        _hospital_column(),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('audience', sa.String(length=300), server_default='', nullable=False),
        sa.Column('mandatory', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('due_days', sa.Integer(), nullable=True),
        sa.Column('validity_months', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='Draft', nullable=False),
        sa.Column('cover_public_id', sa.String(length=300), nullable=True),
        sa.Column('cover_version', sa.String(length=30), nullable=True),
        sa.Column('created_by_name', sa.String(length=200), nullable=True),
        sa.Column('published_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    _indexes('training_courses', 'id', 'course_id', 'hospital_id', 'status', unique=('course_id',))

    op.create_table(
        'training_materials',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('material_id', sa.String(length=50), nullable=False),
        _hospital_column(),
        sa.Column('course_id', sa.String(length=50),
                  sa.ForeignKey('training_courses.course_id', ondelete='CASCADE'), nullable=False),
        sa.Column('position', sa.Integer(), server_default='0', nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('filename', sa.String(length=200), nullable=True),
        sa.Column('content_type', sa.String(length=120), nullable=True),
        sa.Column('size', sa.Integer(), nullable=True),
        sa.Column('content', sa.LargeBinary(), nullable=True),
        sa.Column('public_id', sa.String(length=300), nullable=True),
        sa.Column('version', sa.String(length=30), nullable=True),
        sa.Column('file_format', sa.String(length=20), nullable=True),
        sa.Column('duration_seconds', sa.Integer(), nullable=True),
        sa.Column('url', sa.String(length=1000), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    _indexes('training_materials', 'id', 'material_id', 'hospital_id', 'course_id', unique=('material_id',))

    op.create_table(
        'training_enrolments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('enrolment_id', sa.String(length=50), nullable=False),
        _hospital_column(),
        sa.Column('course_id', sa.String(length=50),
                  sa.ForeignKey('training_courses.course_id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.String(length=50), sa.ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False),
        sa.Column('staff_name', sa.String(length=200), nullable=False),
        sa.Column('staff_role', sa.String(length=40), nullable=True),
        sa.Column('assigned_by_name', sa.String(length=200), nullable=True),
        sa.Column('due_on', sa.String(length=10), nullable=True),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('credential_id', sa.String(length=50), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('course_id', 'user_id', name='uq_training_enrolment'),
    )
    _indexes('training_enrolments', 'id', 'enrolment_id', 'hospital_id', 'course_id', 'user_id', 'due_on',
             unique=('enrolment_id',))

    op.create_table(
        'training_progress',
        sa.Column('id', sa.Integer(), primary_key=True),
        _hospital_column(),
        sa.Column('enrolment_id', sa.String(length=50),
                  sa.ForeignKey('training_enrolments.enrolment_id', ondelete='CASCADE'), nullable=False),
        sa.Column('material_id', sa.String(length=50),
                  sa.ForeignKey('training_materials.material_id', ondelete='CASCADE'), nullable=False),
        sa.Column('done_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('enrolment_id', 'material_id', name='uq_training_progress'),
    )
    _indexes('training_progress', 'id', 'hospital_id', 'enrolment_id', 'material_id')

    op.create_table(
        'sms_messages',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('sms_id', sa.String(length=50), nullable=False),
        _hospital_column(),
        sa.Column('to_number', sa.String(length=20), nullable=False),
        sa.Column('purpose', sa.String(length=30), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('dedupe_key', sa.String(length=150), nullable=True, unique=True),
        sa.Column('status', sa.String(length=20), server_default='Queued', nullable=False),
        sa.Column('provider_ref', sa.String(length=100), nullable=True),
        sa.Column('error', sa.String(length=300), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('sent_at', sa.DateTime(), nullable=True),
    )
    _indexes('sms_messages', 'id', 'sms_id', 'hospital_id', unique=('sms_id',))

    op.create_table(
        'push_subscriptions',
        sa.Column('id', sa.Integer(), primary_key=True),
        _hospital_column(),
        sa.Column('user_id', sa.String(length=50), sa.ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False),
        sa.Column('endpoint', sa.Text(), nullable=False),
        sa.Column('endpoint_hash', sa.String(length=64), nullable=False),
        sa.Column('p256dh', sa.String(length=200), nullable=False),
        sa.Column('auth', sa.String(length=100), nullable=False),
        sa.Column('user_agent', sa.String(length=200), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('last_sent_at', sa.DateTime(), nullable=True),
    )
    _indexes('push_subscriptions', 'id', 'hospital_id', 'user_id', 'endpoint_hash', unique=('endpoint_hash',))

    op.add_column('staff_credentials', sa.Column('course_id', sa.String(length=50), nullable=True))
    op.create_index(op.f('ix_staff_credentials_course_id'), 'staff_credentials', ['course_id'], unique=False)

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
    """Downgrade schema."""
    if op.get_bind().dialect.name == "postgresql":
        for table in NEW_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.drop_index(op.f('ix_staff_credentials_course_id'), table_name='staff_credentials')
    op.drop_column('staff_credentials', 'course_id')
    for table in reversed(NEW_TABLES):
        op.drop_table(table)
