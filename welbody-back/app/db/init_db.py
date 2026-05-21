from sqlalchemy import text
from app.db.session import engine
from app.db.base import Base
import app.models  # noqa: F401


def init_db():
    """Create all tables (new ones only), then apply column-level migrations."""
    Base.metadata.create_all(bind=engine)
    _apply_column_migrations()


def _apply_column_migrations():
    """
    Idempotent ALTER TABLE migrations for columns added after the initial schema.
    Uses ADD COLUMN IF NOT EXISTS (PostgreSQL 9.6+) so re-running is safe.
    """
    migrations = [
        # --- users ---
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS department_id VARCHAR(50)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- patients ---
        "ALTER TABLE patients ADD COLUMN IF NOT EXISTS department_id VARCHAR(50)",
        "ALTER TABLE patients ADD COLUMN IF NOT EXISTS allergies TEXT",
        "ALTER TABLE patients ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- triage ---
        "ALTER TABLE triage ADD COLUMN IF NOT EXISTS nurse_id VARCHAR(50)",
        "ALTER TABLE triage ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- consultations ---
        "ALTER TABLE consultations ADD COLUMN IF NOT EXISTS doctor_id VARCHAR(50)",
        "ALTER TABLE consultations ADD COLUMN IF NOT EXISTS department_id VARCHAR(50)",
        "ALTER TABLE consultations ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- assignments ---
        "ALTER TABLE assignments ADD COLUMN IF NOT EXISTS assigning_doctor_id VARCHAR(50)",
        "ALTER TABLE assignments ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- care_activities ---
        "ALTER TABLE care_activities ADD COLUMN IF NOT EXISTS staff_id VARCHAR(50)",
        "ALTER TABLE care_activities ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- lab_requests ---
        "ALTER TABLE lab_requests ADD COLUMN IF NOT EXISTS doctor_id VARCHAR(50)",
        "ALTER TABLE lab_requests ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- lab_results ---
        "ALTER TABLE lab_results ADD COLUMN IF NOT EXISTS technician_id VARCHAR(50)",
        "ALTER TABLE lab_results ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- prescriptions ---
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- drugs ---
        "ALTER TABLE drugs ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",

        # --- supplies ---
        "ALTER TABLE supplies ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",
    ]

    with engine.connect() as conn:
        for sql in migrations:
            conn.execute(text(sql))
        conn.commit()
    print("Column migrations applied successfully.")
