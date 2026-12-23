"""full patient record: identification, visits (encounters) with triage classification,
record sections and documents; who dispensed a prescription

Revision ID: 0007_patient_record
Revises: 0006_security_hardening

- patients: middle name, age, identification status, hospital/card numbers, who registered.
- triage (one row per visit): encounter number, status, triage category, acuity, TEWS,
  arrival type, disposition.
- clinical_records: the record sections of app/core/clinical_forms.py (encrypted JSON).
- patient_documents: uploaded files (encrypted).
- prescriptions: who dispensed.
- PostgreSQL: the two new tables get the same hospital isolation (row-level security).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_patient_record"
down_revision: Union[str, Sequence[str], None] = "0006_security_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BYPASS = "current_setting('app.rls_bypass', true) = 'on'"
SAME_HOSPITAL = "hospital_id = current_setting('app.hospital_id', true)"
NEW_TABLES = ("clinical_records", "patient_documents")

PATIENT_COLUMNS = [
    sa.Column("middle_name", sa.String(100), nullable=True),
    sa.Column("age", sa.Integer(), nullable=True),
    sa.Column("age_unit", sa.String(10), nullable=True),
    sa.Column("identification_status", sa.String(20), nullable=True),
    sa.Column("patient_type", sa.String(30), nullable=True),
    sa.Column("hospital_number", sa.String(50), nullable=True),
    sa.Column("card_number", sa.String(50), nullable=True),
    sa.Column("registered_by_id", sa.String(50), nullable=True),
    sa.Column("registered_by_name", sa.String(200), nullable=True),
]
TRIAGE_COLUMNS = [
    sa.Column("encounter_number", sa.String(50), nullable=True),
    sa.Column("status", sa.String(40), nullable=True),
    sa.Column("category", sa.String(20), nullable=True),
    sa.Column("acuity", sa.Integer(), nullable=True),
    sa.Column("tews_score", sa.Integer(), nullable=True),
    sa.Column("arrival_type", sa.String(40), nullable=True),
    sa.Column("disposition", sa.String(60), nullable=True),
    sa.Column("updated_at", sa.DateTime(), nullable=True),
]


def upgrade() -> None:
    with op.batch_alter_table("patients") as batch:
        for col in PATIENT_COLUMNS:
            batch.add_column(col)
        batch.create_index("ix_patients_hospital_number", ["hospital_number"])
        batch.create_index("ix_patients_card_number", ["card_number"])
        batch.create_foreign_key("fk_patients_registered_by", "users", ["registered_by_id"], ["user_id"],
                                 ondelete="SET NULL")
    with op.batch_alter_table("triage") as batch:
        for col in TRIAGE_COLUMNS:
            batch.add_column(col)
        batch.create_index("ix_triage_encounter_number", ["encounter_number"])
        batch.create_index("ix_triage_status", ["status"])
    with op.batch_alter_table("prescriptions") as batch:
        batch.add_column(sa.Column("dispensed_by_id", sa.String(50), nullable=True))
        batch.add_column(sa.Column("dispensed_by_name", sa.String(200), nullable=True))
        batch.create_foreign_key("fk_prescriptions_dispensed_by", "users", ["dispensed_by_id"], ["user_id"],
                                 ondelete="SET NULL")

    # Existing visits: give them an encounter number and a status so they show in the queues.
    op.execute("UPDATE triage SET encounter_number = 'ENC-' || substr(triage_id, 5), "
               "status = 'Awaiting Consultation', updated_at = created_at WHERE encounter_number IS NULL")
    op.execute("UPDATE triage SET category = CASE priority WHEN 'emergency' THEN 'Emergency' "
               "WHEN 'urgent' THEN 'Urgent' WHEN 'routine' THEN 'Non-Urgent' END, "
               "acuity = CASE priority WHEN 'emergency' THEN 1 WHEN 'urgent' THEN 3 WHEN 'routine' THEN 4 END "
               "WHERE category IS NULL AND priority IN ('emergency', 'urgent', 'routine')")
    op.execute("UPDATE patients SET identification_status = 'Identified' WHERE identification_status IS NULL")

    op.create_table(
        "clinical_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("hospital_id", sa.String(50), nullable=False),
        sa.Column("patient_id", sa.String(50), nullable=False),
        sa.Column("encounter_id", sa.String(50), nullable=False, server_default=""),
        sa.Column("section", sa.String(40), nullable=False),
        sa.Column("data", sa.Text(), nullable=False),
        sa.Column("updated_by_id", sa.String(50), nullable=True),
        sa.Column("updated_by_name", sa.String(200), nullable=True),
        sa.Column("updated_by_role", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.patient_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("patient_id", "encounter_id", "section", name="uq_clinical_record_section"),
    )
    for col in ("id", "hospital_id", "patient_id", "encounter_id"):
        op.create_index(op.f(f"ix_clinical_records_{col}"), "clinical_records", [col], unique=False)

    op.create_table(
        "patient_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.String(50), nullable=False),
        sa.Column("hospital_id", sa.String(50), nullable=False),
        sa.Column("patient_id", sa.String(50), nullable=False),
        sa.Column("encounter_id", sa.String(50), nullable=True),
        sa.Column("document_type", sa.String(60), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("uploaded_by_id", sa.String(50), nullable=True),
        sa.Column("uploaded_by_name", sa.String(200), nullable=True),
        sa.Column("uploaded_by_role", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.patient_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_patient_documents_document_id"), "patient_documents", ["document_id"], unique=True)
    for col in ("id", "hospital_id", "patient_id"):
        op.create_index(op.f(f"ix_patient_documents_{col}"), "patient_documents", [col], unique=False)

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
    op.drop_table("patient_documents")
    op.drop_table("clinical_records")
    with op.batch_alter_table("prescriptions") as batch:
        batch.drop_constraint("fk_prescriptions_dispensed_by", type_="foreignkey")
        batch.drop_column("dispensed_by_name")
        batch.drop_column("dispensed_by_id")
    with op.batch_alter_table("triage") as batch:
        batch.drop_index("ix_triage_status")
        batch.drop_index("ix_triage_encounter_number")
        for col in reversed(TRIAGE_COLUMNS):
            batch.drop_column(col.name)
    with op.batch_alter_table("patients") as batch:
        batch.drop_constraint("fk_patients_registered_by", type_="foreignkey")
        batch.drop_index("ix_patients_card_number")
        batch.drop_index("ix_patients_hospital_number")
        for col in reversed(PATIENT_COLUMNS):
            batch.drop_column(col.name)
