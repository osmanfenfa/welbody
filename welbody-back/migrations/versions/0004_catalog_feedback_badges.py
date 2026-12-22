"""lab test catalog, staff feedback, staff ID-card badges

Revision ID: 0004_catalog_feedback_badges
Revises: 0003_row_level_security

- lab_test_types: the tests a doctor can order. 100 common hospital tests are seeded
  as a shared catalog (hospital_id NULL, visible to every hospital); a hospital can
  add its own tests, visible only to it.
- feedback: complaints and suggestions from staff to their hospital's admin.
- staff_badges: QR sign-in badges printed on staff ID cards (only a hash is stored).

On PostgreSQL every new table gets the same row-level security as migration 0003.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_catalog_feedback_badges"
down_revision: Union[str, Sequence[str], None] = "0003_row_level_security"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BYPASS = "current_setting('app.rls_bypass', true) = 'on'"
SAME_HOSPITAL = "hospital_id = current_setting('app.hospital_id', true)"

# (code, name, category, specimen, unit, reference range, turnaround hours)
# Reference ranges are typical adult values; each laboratory should confirm its own.
LAB_TESTS = [
    # Hematology
    ("CBC", "Complete Blood Count (FBC)", "Hematology", "Whole blood (EDTA)", None, None, 4),
    ("HB", "Hemoglobin", "Hematology", "Whole blood (EDTA)", "g/dL", "M 13.5-17.5; F 12.0-15.5", 2),
    ("PCV", "Packed Cell Volume (Hematocrit)", "Hematology", "Whole blood (EDTA)", "%", "M 41-53; F 36-46", 2),
    ("WBC", "White Blood Cell Count", "Hematology", "Whole blood (EDTA)", "x10^9/L", "4.0-11.0", 2),
    ("DIFF", "WBC Differential Count", "Hematology", "Whole blood (EDTA)", None, None, 4),
    ("PLT", "Platelet Count", "Hematology", "Whole blood (EDTA)", "x10^9/L", "150-400", 2),
    ("ESR", "Erythrocyte Sedimentation Rate", "Hematology", "Whole blood (EDTA)", "mm/hr", "M 0-15; F 0-20", 2),
    ("RETIC", "Reticulocyte Count", "Hematology", "Whole blood (EDTA)", "%", "0.5-2.5", 4),
    ("PBF", "Peripheral Blood Film", "Hematology", "Whole blood (EDTA)", None, None, 24),
    ("BGRP", "Blood Group & Rh Typing", "Hematology", "Whole blood (EDTA)", None, None, 1),
    ("XMATCH", "Blood Crossmatch", "Hematology", "Whole blood (EDTA) + clotted", None, "Compatible", 2),
    ("SICKLE", "Sickle Cell Screening (Sickling Test)", "Hematology", "Whole blood (EDTA)", None, "Negative", 2),
    ("HBELEC", "Hemoglobin Electrophoresis", "Hematology", "Whole blood (EDTA)", None, "HbAA", 72),
    ("G6PD", "G6PD Screening", "Hematology", "Whole blood (EDTA)", None, "Normal activity", 24),
    ("DAT", "Direct Coombs Test (DAT)", "Hematology", "Whole blood (EDTA)", None, "Negative", 4),
    # Coagulation
    ("PT", "Prothrombin Time", "Coagulation", "Citrated plasma", "seconds", "11.0-13.5", 2),
    ("INR", "International Normalized Ratio (INR)", "Coagulation", "Citrated plasma", None, "0.8-1.1", 2),
    ("APTT", "Activated Partial Thromboplastin Time", "Coagulation", "Citrated plasma", "seconds", "25-35", 2),
    ("FIB", "Fibrinogen", "Coagulation", "Citrated plasma", "g/L", "2.0-4.0", 4),
    ("DDIMER", "D-Dimer", "Coagulation", "Citrated plasma", "mg/L FEU", "< 0.5", 2),
    # Renal and electrolytes
    ("RFT", "Renal Function Test (Urea, Creatinine, Electrolytes)", "Renal & Electrolytes", "Serum", None, None, 4),
    ("UREA", "Blood Urea Nitrogen (BUN)", "Renal & Electrolytes", "Serum", "mg/dL", "7-20", 4),
    ("CREAT", "Serum Creatinine", "Renal & Electrolytes", "Serum", "mg/dL", "M 0.7-1.3; F 0.6-1.1", 4),
    ("ELEC", "Serum Electrolytes (Na, K, Cl, HCO3)", "Renal & Electrolytes", "Serum", "mmol/L", None, 4),
    ("NA", "Sodium", "Renal & Electrolytes", "Serum", "mmol/L", "135-145", 4),
    ("K", "Potassium", "Renal & Electrolytes", "Serum", "mmol/L", "3.5-5.1", 4),
    ("CA", "Calcium (Total)", "Renal & Electrolytes", "Serum", "mg/dL", "8.6-10.3", 4),
    ("MG", "Magnesium", "Renal & Electrolytes", "Serum", "mg/dL", "1.7-2.2", 4),
    ("PHOS", "Phosphate", "Renal & Electrolytes", "Serum", "mg/dL", "2.5-4.5", 4),
    ("URIC", "Uric Acid", "Renal & Electrolytes", "Serum", "mg/dL", "M 3.4-7.0; F 2.4-6.0", 4),
    # Liver and pancreas
    ("LFT", "Liver Function Test (panel)", "Liver & Pancreas", "Serum", None, None, 4),
    ("ALT", "Alanine Aminotransferase (ALT/SGPT)", "Liver & Pancreas", "Serum", "U/L", "7-56", 4),
    ("AST", "Aspartate Aminotransferase (AST/SGOT)", "Liver & Pancreas", "Serum", "U/L", "10-40", 4),
    ("ALP", "Alkaline Phosphatase", "Liver & Pancreas", "Serum", "U/L", "44-147", 4),
    ("GGT", "Gamma-Glutamyl Transferase (GGT)", "Liver & Pancreas", "Serum", "U/L", "M 8-61; F 5-36", 4),
    ("TBIL", "Total Bilirubin", "Liver & Pancreas", "Serum", "mg/dL", "0.1-1.2", 4),
    ("DBIL", "Direct Bilirubin", "Liver & Pancreas", "Serum", "mg/dL", "0.0-0.3", 4),
    ("ALB", "Albumin", "Liver & Pancreas", "Serum", "g/dL", "3.5-5.0", 4),
    ("TP", "Total Protein", "Liver & Pancreas", "Serum", "g/dL", "6.0-8.3", 4),
    ("AMY", "Serum Amylase", "Liver & Pancreas", "Serum", "U/L", "30-110", 4),
    ("LIP", "Serum Lipase", "Liver & Pancreas", "Serum", "U/L", "0-160", 4),
    # Lipids
    ("LIPID", "Lipid Profile", "Lipids", "Serum (fasting)", None, None, 12),
    ("TCHOL", "Total Cholesterol", "Lipids", "Serum", "mg/dL", "< 200", 12),
    ("TG", "Triglycerides", "Lipids", "Serum (fasting)", "mg/dL", "< 150", 12),
    ("HDL", "HDL Cholesterol", "Lipids", "Serum", "mg/dL", "> 40", 12),
    ("LDL", "LDL Cholesterol", "Lipids", "Serum", "mg/dL", "< 100", 12),
    # Diabetes and endocrine
    ("FBS", "Fasting Blood Sugar", "Diabetes & Endocrine", "Fluoride plasma", "mg/dL", "70-99", 1),
    ("RBS", "Random Blood Sugar", "Diabetes & Endocrine", "Fluoride plasma / capillary", "mg/dL", "< 140", 1),
    ("OGTT", "Oral Glucose Tolerance Test", "Diabetes & Endocrine", "Fluoride plasma", "mg/dL", "2 h < 140", 3),
    ("HBA1C", "Glycated Hemoglobin (HbA1c)", "Diabetes & Endocrine", "Whole blood (EDTA)", "%", "< 5.7", 24),
    ("TSH", "Thyroid Stimulating Hormone (TSH)", "Diabetes & Endocrine", "Serum", "mIU/L", "0.4-4.0", 24),
    ("FT4", "Free T4", "Diabetes & Endocrine", "Serum", "ng/dL", "0.8-1.8", 24),
    ("FT3", "Free T3", "Diabetes & Endocrine", "Serum", "pg/mL", "2.3-4.2", 24),
    ("BHCG", "Serum Beta-hCG (quantitative)", "Diabetes & Endocrine", "Serum", "mIU/mL", None, 4),
    ("UPT", "Urine Pregnancy Test", "Diabetes & Endocrine", "Urine", None, "Negative", 1),
    ("PRL", "Prolactin", "Diabetes & Endocrine", "Serum", "ng/mL", "M 4-15; F 4-23", 24),
    # Cardiac
    ("TROP", "Troponin I", "Cardiac", "Serum", "ng/mL", "< 0.04", 1),
    ("CKMB", "CK-MB", "Cardiac", "Serum", "ng/mL", "< 5", 2),
    ("CK", "Creatine Kinase (Total)", "Cardiac", "Serum", "U/L", "22-198", 4),
    ("BNP", "B-type Natriuretic Peptide (BNP)", "Cardiac", "Plasma (EDTA)", "pg/mL", "< 100", 4),
    ("LDH", "Lactate Dehydrogenase (LDH)", "Cardiac", "Serum", "U/L", "140-280", 4),
    # Inflammation and immunology
    ("CRP", "C-Reactive Protein (CRP)", "Immunology", "Serum", "mg/L", "< 10", 2),
    ("RF", "Rheumatoid Factor", "Immunology", "Serum", "IU/mL", "< 14", 24),
    ("ASO", "Antistreptolysin O Titre (ASOT)", "Immunology", "Serum", "IU/mL", "< 200", 24),
    ("ANA", "Antinuclear Antibody (ANA)", "Immunology", "Serum", None, "Negative", 72),
    # Infectious disease and serology
    ("MPRDT", "Malaria Rapid Diagnostic Test (RDT)", "Infectious Disease", "Whole blood", None, "Negative", 1),
    ("MPBF", "Malaria Parasite Blood Film (thick & thin)", "Infectious Disease", "Whole blood (EDTA)", None, "No parasites seen", 2),
    ("WIDAL", "Widal Test (Typhoid)", "Infectious Disease", "Serum", "titre", "< 1:80", 2),
    ("TYPHRDT", "Typhoid IgM/IgG Rapid Test", "Infectious Disease", "Serum", None, "Negative", 1),
    ("HIV", "HIV 1/2 Rapid Test", "Infectious Disease", "Whole blood / serum", None, "Non-reactive", 1),
    ("HIVVL", "HIV Viral Load", "Infectious Disease", "Plasma (EDTA)", "copies/mL", "Undetectable", 168),
    ("CD4", "CD4 Count", "Infectious Disease", "Whole blood (EDTA)", "cells/uL", "500-1500", 24),
    ("HBSAG", "Hepatitis B Surface Antigen (HBsAg)", "Infectious Disease", "Serum", None, "Negative", 1),
    ("HCV", "Hepatitis C Antibody", "Infectious Disease", "Serum", None, "Negative", 1),
    ("VDRL", "VDRL / RPR (Syphilis)", "Infectious Disease", "Serum", None, "Non-reactive", 2),
    ("HPYL", "H. pylori Antigen Test", "Infectious Disease", "Stool", None, "Negative", 2),
    ("DENGUE", "Dengue NS1/IgM/IgG Rapid Test", "Infectious Disease", "Serum", None, "Negative", 1),
    ("LASSA", "Lassa Fever PCR", "Infectious Disease", "Whole blood (EDTA)", None, "Not detected", 24),
    ("COVPCR", "SARS-CoV-2 PCR", "Infectious Disease", "Nasopharyngeal swab", None, "Not detected", 24),
    ("GENEX", "GeneXpert MTB/RIF", "Infectious Disease", "Sputum", None, "MTB not detected", 24),
    ("AFB", "Sputum AFB Smear (Ziehl-Neelsen)", "Infectious Disease", "Sputum", None, "No AFB seen", 24),
    # Microbiology
    ("BCS", "Blood Culture & Sensitivity", "Microbiology", "Blood culture bottle", None, "No growth", 72),
    ("UCS", "Urine Culture & Sensitivity", "Microbiology", "Urine (midstream)", None, "No significant growth", 48),
    ("SPCS", "Sputum Culture & Sensitivity", "Microbiology", "Sputum", None, "Normal flora", 72),
    ("WSCS", "Wound Swab Culture & Sensitivity", "Microbiology", "Wound swab", None, "No growth", 72),
    ("HVS", "High Vaginal Swab (M/C/S)", "Microbiology", "Vaginal swab", None, None, 48),
    ("STCS", "Stool Culture & Sensitivity", "Microbiology", "Stool", None, "No pathogens isolated", 72),
    ("GRAM", "Gram Stain", "Microbiology", "Any specimen", None, None, 2),
    ("CSF", "CSF Analysis (cells, protein, glucose, Gram stain)", "Microbiology", "Cerebrospinal fluid", None, None, 4),
    # Urine and stool
    ("UA", "Urinalysis (dipstick & microscopy)", "Urine & Stool", "Urine", None, None, 1),
    ("U24P", "24-hour Urine Protein", "Urine & Stool", "24-hour urine", "mg/24h", "< 150", 24),
    ("UACR", "Urine Albumin-Creatinine Ratio", "Urine & Stool", "Urine (spot)", "mg/g", "< 30", 24),
    ("STRE", "Stool Routine Examination (Ova & Parasites)", "Urine & Stool", "Stool", None, "No ova or parasites seen", 2),
    ("FOBT", "Fecal Occult Blood Test", "Urine & Stool", "Stool", None, "Negative", 2),
    # Vitamins, iron and other
    ("IRON", "Iron Studies (Iron, TIBC, Transferrin saturation)", "Vitamins & Minerals", "Serum", None, None, 24),
    ("FERR", "Ferritin", "Vitamins & Minerals", "Serum", "ng/mL", "M 24-336; F 11-307", 24),
    ("B12", "Vitamin B12", "Vitamins & Minerals", "Serum", "pg/mL", "200-900", 48),
    ("VITD", "Vitamin D (25-OH)", "Vitamins & Minerals", "Serum", "ng/mL", "30-100", 48),
    ("ABG", "Arterial Blood Gas", "Other", "Arterial blood (heparinised)", None, "pH 7.35-7.45", 1),
    ("PSA", "Prostate Specific Antigen (PSA)", "Other", "Serum", "ng/mL", "< 4.0", 24),
]


def _grant_to_app_roles(tables: list[str]) -> None:
    """Give the API's restricted role access to the new tables, if that role exists.

    create_app_role.sql sets default privileges for tables the owner creates, but
    granting explicitly keeps this migration correct even where that was skipped.
    """
    table_list = ", ".join(tables)
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'welbody_app') THEN
            EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON {table_list} TO welbody_app';
            EXECUTE 'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO welbody_app';
          END IF;
        END $$;
    """)


def _enable_rls(table: str, using: str, check: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({BYPASS} OR {using}) WITH CHECK ({BYPASS} OR {check})")


def upgrade() -> None:
    lab_test_types = op.create_table(
        "lab_test_types",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("hospital_id", sa.String(length=50), nullable=True),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("specimen", sa.String(length=60), nullable=True),
        sa.Column("unit", sa.String(length=40), nullable=True),
        sa.Column("reference_range", sa.String(length=120), nullable=True),
        sa.Column("turnaround_hours", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hospital_id", "code", name="uq_lab_test_types_hospital_code"),
    )
    op.create_index(op.f("ix_lab_test_types_id"), "lab_test_types", ["id"], unique=False)
    op.create_index(op.f("ix_lab_test_types_hospital_id"), "lab_test_types", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_lab_test_types_code"), "lab_test_types", ["code"], unique=False)
    op.create_index(op.f("ix_lab_test_types_category"), "lab_test_types", ["category"], unique=False)

    op.create_table(
        "feedback",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("feedback_id", sa.String(length=50), nullable=False),
        sa.Column("hospital_id", sa.String(length=50), nullable=False),
        sa.Column("user_id", sa.String(length=50), nullable=True),
        sa.Column("submitted_by_name", sa.String(length=200), nullable=True),
        sa.Column("submitted_by_role", sa.String(length=50), nullable=True),
        sa.Column("is_anonymous", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
        sa.Column("admin_response", sa.Text(), nullable=True),
        sa.Column("responded_by", sa.String(length=200), nullable=True),
        sa.Column("responded_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_feedback_id"), "feedback", ["id"], unique=False)
    op.create_index(op.f("ix_feedback_feedback_id"), "feedback", ["feedback_id"], unique=True)
    op.create_index(op.f("ix_feedback_hospital_id"), "feedback", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_feedback_user_id"), "feedback", ["user_id"], unique=False)
    op.create_index(op.f("ix_feedback_category"), "feedback", ["category"], unique=False)
    op.create_index(op.f("ix_feedback_status"), "feedback", ["status"], unique=False)

    op.create_table(
        "staff_badges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("badge_id", sa.String(length=50), nullable=False),
        sa.Column("user_id", sa.String(length=50), nullable=False),
        sa.Column("hospital_id", sa.String(length=50), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("issued_by", sa.String(length=50), nullable=True),
        sa.Column("issued_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.hospital_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_staff_badges_id"), "staff_badges", ["id"], unique=False)
    op.create_index(op.f("ix_staff_badges_badge_id"), "staff_badges", ["badge_id"], unique=True)
    op.create_index(op.f("ix_staff_badges_user_id"), "staff_badges", ["user_id"], unique=False)
    op.create_index(op.f("ix_staff_badges_hospital_id"), "staff_badges", ["hospital_id"], unique=False)

    op.bulk_insert(lab_test_types, [
        {"hospital_id": None, "code": code, "name": name, "category": category, "specimen": specimen,
         "unit": unit, "reference_range": ref, "turnaround_hours": hours, "is_active": True}
        for code, name, category, specimen, unit, ref, hours in LAB_TESTS
    ])

    if op.get_bind().dialect.name == "postgresql":
        # Shared catalog rows (hospital_id NULL) are readable by everyone but can only be
        # changed by migrations; a hospital reads and writes only its own extra tests.
        _enable_rls("lab_test_types", f"hospital_id IS NULL OR {SAME_HOSPITAL}", SAME_HOSPITAL)
        _enable_rls("feedback", SAME_HOSPITAL, SAME_HOSPITAL)
        _enable_rls("staff_badges", SAME_HOSPITAL, SAME_HOSPITAL)
        _grant_to_app_roles(["lab_test_types", "feedback", "staff_badges"])


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in ("staff_badges", "feedback", "lab_test_types"):
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.drop_index(op.f("ix_staff_badges_hospital_id"), table_name="staff_badges")
    op.drop_index(op.f("ix_staff_badges_user_id"), table_name="staff_badges")
    op.drop_index(op.f("ix_staff_badges_badge_id"), table_name="staff_badges")
    op.drop_index(op.f("ix_staff_badges_id"), table_name="staff_badges")
    op.drop_table("staff_badges")
    op.drop_index(op.f("ix_feedback_status"), table_name="feedback")
    op.drop_index(op.f("ix_feedback_category"), table_name="feedback")
    op.drop_index(op.f("ix_feedback_user_id"), table_name="feedback")
    op.drop_index(op.f("ix_feedback_hospital_id"), table_name="feedback")
    op.drop_index(op.f("ix_feedback_feedback_id"), table_name="feedback")
    op.drop_index(op.f("ix_feedback_id"), table_name="feedback")
    op.drop_table("feedback")
    op.drop_index(op.f("ix_lab_test_types_category"), table_name="lab_test_types")
    op.drop_index(op.f("ix_lab_test_types_code"), table_name="lab_test_types")
    op.drop_index(op.f("ix_lab_test_types_hospital_id"), table_name="lab_test_types")
    op.drop_index(op.f("ix_lab_test_types_id"), table_name="lab_test_types")
    op.drop_table("lab_test_types")
