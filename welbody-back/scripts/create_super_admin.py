"""
Create a Super Admin account (the people who run Welbody, not a hospital).

    python -m scripts.create_super_admin <username>

It asks for the password (nothing is shown while you type). Uses DATABASE_URL, so run it with
the settings of the database you mean. There is no web page that does this, on purpose.
Two-step sign-in is always required: it is set up at the first sign-in.
"""
import getpass
import os
import sys
from uuid import uuid4

from fastapi import HTTPException

from app.core import password_policy
from app.core.security import SUPER_ADMIN
from app.db.session import SessionLocal
from app.db.tenant import system_access
from app.models.user import User
from app.services.audit_service import AuditService
from app.utils.auth_utils import hash_password


def create(username: str, password: str) -> str:
    """Returns the new user_id; raises ValueError with what is wrong."""
    username = username.strip()
    if not 3 <= len(username) <= 100:
        raise ValueError("The username needs 3 to 100 characters.")
    try:
        password_policy.check(password, [username])
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from None
    db = SessionLocal()
    try:
        with system_access(db):
            if db.query(User).filter(User.username == username).first():
                raise ValueError("That username is taken.")
            user = User(user_id=f"USR-{uuid4().hex[:8].upper()}", username=username, role=SUPER_ADMIN,
                        hashed_password=hash_password(password), hospital_id=None, is_active=True)
            db.add(user)
            db.commit()
            user_id = user.user_id
            AuditService.log_event(db=db, event_type="PLATFORM_ADMIN_CREATED", user_id=user_id, username=username,
                                   details="Super Admin created by scripts/create_super_admin.py")
            return user_id
    finally:
        db.close()


def main(username: str) -> int:
    password = os.environ.pop("SUPER_ADMIN_PASSWORD", None)  # for automated tests
    if password is None:
        password = getpass.getpass("Password (at least 10 characters): ")
        if password != getpass.getpass("The same password again: "):
            print("The passwords are different. Nothing was created.")
            return 1
    try:
        create(username, password)
    except ValueError as exc:
        print(f"{exc} Nothing was created.")
        return 1
    print(f"Super Admin {username!r} created. Sign in on the normal sign-in page and set up two-step sign-in.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
