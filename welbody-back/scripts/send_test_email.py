"""
Check that Welbody can send emails (the sign-up codes), before setting it up on the server.

    python -m scripts.send_test_email you@example.com

It asks for the Brevo API key (nothing is shown while you type or paste) and the sender
address, unless BREVO_API_KEY and EMAIL_FROM are already set. Nothing is saved.
"""
import getpass
import sys

from app.core.config import settings
from app.services import email_service

HINTS = (
    ("key not found", "The API key is wrong. Copy it again from Brevo: SMTP & API > API keys. It starts with xkeysib-."),
    ("ip address", "Brevo blocked this computer's address. Turn blocking off: Settings > Security > Authorized IPs."),
    ("sender", "The sender is not confirmed in Brevo. Add it under Senders and enter the code Brevo emails you."),
    ("not yet activated", "Brevo has not activated sending on your account. Contact Brevo support."),
)


def main(to: str) -> int:
    settings.BREVO_API_KEY = settings.BREVO_API_KEY or getpass.getpass("Brevo API key: ").strip()
    settings.EMAIL_FROM = settings.EMAIL_FROM or input("Sender address (EMAIL_FROM): ").strip()
    if not (settings.BREVO_API_KEY and settings.EMAIL_FROM):
        print("Both are needed. Nothing was sent.")
        return 1
    if settings.BREVO_API_KEY.startswith("xsmtpsib-"):
        print("That is an SMTP key. Welbody needs the API key, which starts with xkeysib-.")
        return 1
    text = "This is a test from Welbody. If you can read it, sign-up codes will arrive too."
    try:
        email_service.send(to, "Welbody test email", text, f"<p>{text}</p>")
    except email_service.EmailError as exc:
        print(f"Not sent. Brevo said: {exc}")
        print(next((hint for word, hint in HINTS if word in str(exc).lower()), ""))
        return 1
    print(f"Brevo accepted the email to {to}. Check the inbox, and the spam folder.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
