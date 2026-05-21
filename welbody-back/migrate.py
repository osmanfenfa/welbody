"""
One-time migration: add department_id to users and create departments table if missing.
Run from welbody-back/: python migrate.py
"""
from sqlalchemy import text
from app.db.session import engine
import app.models  # noqa: F401 — registers all models
from app.db.base import Base

def run():
    Base.metadata.create_all(bind=engine)   # creates any missing tables (e.g. departments)

    with engine.connect() as conn:
        # Check whether the column already exists before adding it
        result = conn.execute(text("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = 'users' AND column_name = 'department_id'
        """))
        if result.fetchone() is None:
            print("Adding department_id column to users table...")
            conn.execute(text("""
                ALTER TABLE users
                ADD COLUMN department_id VARCHAR(50) NULL
                    REFERENCES departments(department_id) ON DELETE SET NULL
            """))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_department_id ON users(department_id)"))
            conn.commit()
            print("Done.")
        else:
            print("department_id column already exists — nothing to do.")

if __name__ == "__main__":
    run()
