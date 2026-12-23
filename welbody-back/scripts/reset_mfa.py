"""
Turn off two-step sign-in for one account (lost phone and no recovery codes left).

Run on the server, by someone with database access, after confirming the person's
identity in person:

    python -m scripts.reset_mfa <username>

The account's sessions are ended. At the next sign-in an admin must set up two-step
sign-in again. The reset is written to the audit log.
"""
import sys

from app.db.session import SessionLocal
from app.db.tenant import system_access
from app.models.user import User
from app.services import mfa_service
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService


def main(username: str) -> int:
    db = SessionLocal()
    try:
        with system_access(db):
            user = db.query(User).filter(User.username == username).first()
            if not user:
                print(f"No account named {username!r}.")
                return 1
            mfa_service.reset(user)
            AuthService.revoke_all_for_user(db, user.user_id)
            db.commit()
            AuditService.log_event(db=db, event_type="MFA_RESET", hospital_id=user.hospital_id, user_id=user.user_id,
                                   username=user.username, details="two-step sign-in reset by scripts/reset_mfa.py")
            print(f"Two-step sign-in turned off for {username}. They will set it up again at the next sign-in.")
            return 0
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
