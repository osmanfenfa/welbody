"""training: modules, quizzes and final assessments, completion rules, practical sign-off and
approval, numbered certificates that can be verified; richer course details

Revision ID: 0010_training_modules
Revises: 0009_training

Existing courses keep working: their parts are moved into one module called "Course content",
and their enrolments get a status from what was already recorded.
PostgreSQL: every new table gets the same hospital isolation (row-level security).
"""
from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = '0010_training_modules'
down_revision: Union[str, Sequence[str], None] = '0009_training'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BYPASS = "current_setting('app.rls_bypass', true) = 'on'"
SAME_HOSPITAL = "hospital_id = current_setting('app.hospital_id', true)"
NEW_TABLES = ("training_modules", "training_opens", "training_assessments", "training_questions",
              "training_attempts", "training_certificates")

T, F = sa.true(), sa.false()

COURSE_COLUMNS = [
    sa.Column('code', sa.String(30), nullable=True),
    sa.Column('category', sa.String(60), nullable=True),
    sa.Column('level', sa.String(20), nullable=True),
    sa.Column('course_type', sa.String(40), nullable=True),
    sa.Column('objectives', sa.Text(), nullable=True),
    sa.Column('outcomes', sa.Text(), nullable=True),
    sa.Column('tags', sa.String(300), nullable=True),
    sa.Column('duration_hours', sa.Integer(), nullable=True),
    sa.Column('all_staff', sa.Boolean(), server_default=F, nullable=False),
    sa.Column('departments', sa.String(600), server_default='', nullable=False),
    sa.Column('starts_on', sa.String(10), nullable=True),
    sa.Column('ends_on', sa.String(10), nullable=True),
    sa.Column('enrol_by', sa.String(10), nullable=True),
    sa.Column('grace_days', sa.Integer(), server_default='0', nullable=False),
    sa.Column('prerequisites', sa.String(600), server_default='', nullable=False),
    sa.Column('strict_order', sa.Boolean(), server_default=T, nullable=False),
    sa.Column('completion_percent', sa.Integer(), server_default='100', nullable=False),
    sa.Column('require_all_modules', sa.Boolean(), server_default=T, nullable=False),
    sa.Column('require_assessments', sa.Boolean(), server_default=T, nullable=False),
    sa.Column('require_practical', sa.Boolean(), server_default=F, nullable=False),
    sa.Column('practical_notes', sa.Text(), nullable=True),
    sa.Column('require_approval', sa.Boolean(), server_default=F, nullable=False),
    sa.Column('certificate', sa.Boolean(), server_default=T, nullable=False),
    sa.Column('signatory_name', sa.String(200), nullable=True),
    sa.Column('signatory_title', sa.String(200), nullable=True),
    sa.Column('updated_by_name', sa.String(200), nullable=True),
    sa.Column('published_by_name', sa.String(200), nullable=True),
]
MATERIAL_COLUMNS = [
    sa.Column('body', sa.Text(), nullable=True),
    sa.Column('mandatory', sa.Boolean(), server_default=T, nullable=False),
    sa.Column('allow_download', sa.Boolean(), server_default=T, nullable=False),
    sa.Column('est_minutes', sa.Integer(), nullable=True),
    sa.Column('created_by_name', sa.String(200), nullable=True),
]
ENROLMENT_COLUMNS = [
    sa.Column('department_id', sa.String(50), nullable=True),
    sa.Column('enrol_type', sa.String(20), server_default='Automatic', nullable=False),
    sa.Column('status', sa.String(20), server_default='Enrolled', nullable=False),
    sa.Column('submitted_at', sa.DateTime(), nullable=True),
    sa.Column('withdrawn_at', sa.DateTime(), nullable=True),
    sa.Column('practical_signed_by_name', sa.String(200), nullable=True),
    sa.Column('practical_signed_at', sa.DateTime(), nullable=True),
    sa.Column('practical_result', sa.Text(), nullable=True),
    sa.Column('approved_by_name', sa.String(200), nullable=True),
    sa.Column('approved_at', sa.DateTime(), nullable=True),
    sa.Column('final_score', sa.Integer(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
]


def _hospital_column() -> sa.Column:
    return sa.Column('hospital_id', sa.String(length=50),
                     sa.ForeignKey('hospitals.hospital_id', ondelete='CASCADE'), nullable=False)


def _indexes(table: str, *columns: str, unique: tuple[str, ...] = ()) -> None:
    for col in columns:
        op.create_index(op.f(f'ix_{table}_{col}'), table, [col], unique=col in unique)


def _fk(column: str, target: str, nullable: bool = False) -> sa.Column:
    return sa.Column(column, sa.String(50), sa.ForeignKey(target, ondelete='CASCADE'), nullable=nullable)


def upgrade() -> None:
    for col in COURSE_COLUMNS:
        op.add_column('training_courses', col)
    for col in ENROLMENT_COLUMNS:
        op.add_column('training_enrolments', col)
    op.create_index(op.f('ix_training_enrolments_status'), 'training_enrolments', ['status'], unique=False)

    op.create_table(
        'training_modules',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('module_id', sa.String(50), nullable=False),
        _hospital_column(),
        _fk('course_id', 'training_courses.course_id'),
        sa.Column('position', sa.Integer(), server_default='0', nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('objectives', sa.Text(), nullable=True),
        sa.Column('est_minutes', sa.Integer(), nullable=True),
        sa.Column('mandatory', sa.Boolean(), server_default=T, nullable=False),
        sa.Column('unlock', sa.String(20), server_default='after_previous', nullable=False),
        sa.Column('opens_on', sa.String(10), nullable=True),
        sa.Column('status', sa.String(20), server_default='Published', nullable=False),
        sa.Column('created_by_name', sa.String(200), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    _indexes('training_modules', 'id', 'module_id', 'hospital_id', 'course_id', unique=('module_id',))

    with op.batch_alter_table('training_materials') as b:
        for col in MATERIAL_COLUMNS:
            b.add_column(col)
        b.add_column(sa.Column('module_id', sa.String(50), nullable=True))
        b.create_foreign_key('fk_training_materials_module_id', 'training_modules', ['module_id'], ['module_id'],
                             ondelete='CASCADE')
    op.create_index(op.f('ix_training_materials_module_id'), 'training_materials', ['module_id'], unique=False)

    op.create_table(
        'training_opens',
        sa.Column('id', sa.Integer(), primary_key=True),
        _hospital_column(),
        _fk('enrolment_id', 'training_enrolments.enrolment_id'),
        _fk('material_id', 'training_materials.material_id'),
        sa.Column('opened_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('enrolment_id', 'material_id', name='uq_training_open'),
    )
    _indexes('training_opens', 'id', 'hospital_id', 'enrolment_id', 'material_id')

    op.create_table(
        'training_assessments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('assessment_id', sa.String(50), nullable=False),
        _hospital_column(),
        _fk('course_id', 'training_courses.course_id'),
        _fk('module_id', 'training_modules.module_id', nullable=True),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('instructions', sa.Text(), nullable=True),
        sa.Column('pass_mark', sa.Integer(), server_default='70', nullable=False),
        sa.Column('max_attempts', sa.Integer(), nullable=True),
        sa.Column('time_limit_minutes', sa.Integer(), nullable=True),
        sa.Column('shuffle_questions', sa.Boolean(), server_default=T, nullable=False),
        sa.Column('shuffle_options', sa.Boolean(), server_default=T, nullable=False),
        sa.Column('show_answers', sa.Boolean(), server_default=T, nullable=False),
        sa.Column('mandatory', sa.Boolean(), server_default=T, nullable=False),
        sa.Column('created_by_name', sa.String(200), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    _indexes('training_assessments', 'id', 'assessment_id', 'hospital_id', 'course_id', 'module_id',
             unique=('assessment_id',))

    op.create_table(
        'training_questions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('question_id', sa.String(50), nullable=False),
        _hospital_column(),
        _fk('assessment_id', 'training_assessments.assessment_id'),
        sa.Column('position', sa.Integer(), server_default='0', nullable=False),
        sa.Column('kind', sa.String(12), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('options', sa.Text(), nullable=False),
        sa.Column('correct', sa.Text(), nullable=False),
        sa.Column('marks', sa.Integer(), server_default='1', nullable=False),
        sa.Column('explanation', sa.Text(), nullable=True),
    )
    _indexes('training_questions', 'id', 'question_id', 'hospital_id', 'assessment_id', unique=('question_id',))

    op.create_table(
        'training_attempts',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('attempt_id', sa.String(50), nullable=False),
        _hospital_column(),
        _fk('enrolment_id', 'training_enrolments.enrolment_id'),
        _fk('assessment_id', 'training_assessments.assessment_id'),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('started_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('deadline_at', sa.DateTime(), nullable=True),
        sa.Column('submitted_at', sa.DateTime(), nullable=True),
        sa.Column('layout', sa.Text(), nullable=False),
        sa.Column('answers', sa.Text(), nullable=True),
        sa.Column('score', sa.Integer(), nullable=True),
        sa.Column('total', sa.Integer(), nullable=True),
        sa.Column('percent', sa.Integer(), nullable=True),
        sa.Column('passed', sa.Boolean(), nullable=True),
        sa.Column('late', sa.Boolean(), server_default=F, nullable=False),
    )
    _indexes('training_attempts', 'id', 'attempt_id', 'hospital_id', 'enrolment_id', 'assessment_id',
             unique=('attempt_id',))

    op.create_table(
        'training_certificates',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('certificate_id', sa.String(50), nullable=False),
        sa.Column('number', sa.String(60), nullable=False),
        sa.Column('verify_code', sa.String(40), nullable=False),
        _hospital_column(),
        _fk('enrolment_id', 'training_enrolments.enrolment_id'),
        sa.Column('course_id', sa.String(50), nullable=False),
        sa.Column('user_id', sa.String(50), sa.ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False),
        sa.Column('credential_id', sa.String(50), nullable=True),
        sa.Column('staff_name', sa.String(200), nullable=False),
        sa.Column('staff_role', sa.String(40), nullable=True),
        sa.Column('course_title', sa.String(200), nullable=False),
        sa.Column('score', sa.Integer(), nullable=True),
        sa.Column('issued_on', sa.String(10), nullable=False),
        sa.Column('expires_on', sa.String(10), nullable=True),
        sa.Column('status', sa.String(20), server_default='Active', nullable=False),
        sa.Column('issued_by_name', sa.String(200), nullable=True),
        sa.Column('approved_by_name', sa.String(200), nullable=True),
        sa.Column('revoked_reason', sa.Text(), nullable=True),
        sa.Column('revoked_by_name', sa.String(200), nullable=True),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    _indexes('training_certificates', 'id', 'certificate_id', 'number', 'verify_code', 'hospital_id', 'enrolment_id',
             'course_id', 'user_id', 'credential_id', unique=('certificate_id', 'number', 'verify_code'))

    _move_existing_courses()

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


def _move_existing_courses() -> None:
    """Courses made before modules existed: their parts go into one module, and enrolments get a status."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(sa.text("SELECT set_config('app.rls_bypass', 'on', true)"))
    courses = bind.execute(sa.text("SELECT course_id, hospital_id, created_by_name FROM training_courses")).fetchall()
    for course_id, hospital_id, by in courses:
        module_id = f"MOD-{uuid4().hex[:12].upper()}"
        bind.execute(sa.text(
            "INSERT INTO training_modules (module_id, hospital_id, course_id, position, title, mandatory, unlock, "
            "status, created_by_name) VALUES (:m, :h, :c, 1, 'Course content', :t, 'immediate', 'Published', :by)"),
            {"m": module_id, "h": hospital_id, "c": course_id, "t": True, "by": by})
        bind.execute(sa.text("UPDATE training_materials SET module_id = :m WHERE course_id = :c"),
                     {"m": module_id, "c": course_id})
    bind.execute(sa.text("UPDATE training_enrolments SET status = 'Completed', submitted_at = completed_at "
                         "WHERE completed_at IS NOT NULL"))
    bind.execute(sa.text("UPDATE training_enrolments SET status = 'In progress' "
                         "WHERE completed_at IS NULL AND started_at IS NOT NULL"))
    bind.execute(sa.text("UPDATE training_enrolments SET enrol_type = 'Manual' WHERE assigned_by_name IS NOT NULL "
                         "AND assigned_by_name NOT IN (SELECT created_by_name FROM training_courses c "
                         "WHERE c.course_id = training_enrolments.course_id AND c.created_by_name IS NOT NULL)"))


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in NEW_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    for table in ('training_certificates', 'training_attempts', 'training_questions', 'training_assessments',
                  'training_opens'):
        op.drop_table(table)
    op.drop_index(op.f('ix_training_materials_module_id'), table_name='training_materials')
    with op.batch_alter_table('training_materials') as b:
        b.drop_constraint('fk_training_materials_module_id', type_='foreignkey')
        b.drop_column('module_id')
        for col in reversed(MATERIAL_COLUMNS):
            b.drop_column(col.name)
    op.drop_table('training_modules')
    op.drop_index(op.f('ix_training_enrolments_status'), table_name='training_enrolments')
    for col in reversed(ENROLMENT_COLUMNS):
        op.drop_column('training_enrolments', col.name)
    for col in reversed(COURSE_COLUMNS):
        op.drop_column('training_courses', col.name)
