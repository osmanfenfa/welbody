"""
How Welbody's emails look. Mail programs ignore style sheets and most modern CSS, so this is
tables with inline styles. The logo is a normal web image (Gmail drops embedded ones); where
images are blocked, a navy "W" stands in its place.
"""
import re
from datetime import datetime, timezone
from html import escape

from app.core.config import settings

LOGO_PATH = "/email/logo.png"  # served by app/main.py
_FONT = "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def shown_name(name: str | None) -> str:
    """The name as typed at sign-up, or nothing if it does not look like a person's name: anyone
    can type anything there, and it must not carry a message or a link to someone else's inbox."""
    name = " ".join((name or "").split())
    plain = len(name) <= 60 and all(c.isalpha() or c in " '’-." for c in name) and not re.search(r"\.\S", name)
    return name if plain else ""


def _logo() -> str:
    style = "display:block;border:0;color:#0a2a66;font-size:26px;font-weight:bold;line-height:40px"
    if not settings.PUBLIC_API_URL.startswith("https://"):
        return f'<span style="{style}">W</span>'
    return f'<img src="{escape(settings.PUBLIC_API_URL + LOGO_PATH)}" width="40" height="40" alt="W" style="{style}">'


def signup_code(code: str, minutes: int, name: str | None = None) -> tuple[str, str]:
    """(plain text, HTML) of the email with the sign-up code."""
    name = shown_name(name)
    support = settings.SUPPORT_EMAIL if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", settings.SUPPORT_EMAIL) else ""
    year = datetime.now(timezone.utc).year
    enter = "Enter this code on the sign-up page to confirm your email."
    valid = f"The code works for {minutes} minutes."
    privacy = ("Keep this code to yourself. Welbody will never ask for your code or password by phone, message or email. "
               "Patient information in Welbody is seen only by the staff of your own hospital.")
    intended = f"This email was intended for {name}." if name else ""
    why = "You're receiving this email because you (or someone using this email) asked to create a Welbody account."
    ignore = "Didn't sign up for Welbody? Ignore this email: no account is created without the code."
    contact = f"Need help? Write to {support}" if support else ""

    text = "\n\n".join(p for p in ("Thank you for signing up", f"{enter}\n\n{code}\n\n{valid}",
                                   f"Your privacy is important\n{privacy}", intended, f"{why}\n{ignore}", contact,
                                   f"© {year} Welbody") if p)

    small = f"{_FONT};font-size:12px;line-height:18px;color:#334155"
    foot = "".join(f'<p style="margin:0 0 14px;{small}">{p}</p>' for p in (
        escape(intended), f"{escape(why)}<br>{escape(ignore)}",
        f'Need help? <a href="mailto:{escape(support)}" style="color:#0f766e">{escape(support)}</a>' if support else "") if p)
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Your Welbody code</title></head>
<body style="margin:0;padding:0;background:#f1efec">
<div style="display:none;max-height:0;overflow:hidden">{escape(enter)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1efec"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:512px;background:#ffffff">
<tr><td style="padding:24px 24px 0">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
    <td width="40">{_logo()}</td>
    <td align="right" style="{_FONT};font-size:14px;color:#1e293b">{escape(name)}</td>
  </tr></table>
</td></tr>
<tr><td style="padding:24px 32px 32px">
  <h1 style="margin:0 0 16px;{_FONT};font-size:24px;line-height:30px;font-weight:600;color:#0f172a">Thank you for signing up</h1>
  <p style="margin:0 0 12px;{_FONT};font-size:16px;line-height:22px;color:#1e293b">{escape(enter)}</p>
  <p style="margin:0 0 8px;{_FONT};font-size:32px;line-height:42px;font-weight:600;letter-spacing:2px;color:#0f766e">{code}</p>
  <p style="margin:0 0 24px;{_FONT};font-size:14px;line-height:20px;color:#64748b">{escape(valid)}</p>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e2e8f0"><tr><td style="padding:16px">
    <p style="margin:0 0 8px;{_FONT};font-size:16px;line-height:22px;font-weight:600;color:#0f172a">&#128737;&#65039;&nbsp; Your privacy is important</p>
    <p style="margin:0;{_FONT};font-size:14px;line-height:20px;color:#64748b">{escape(privacy)}</p>
  </td></tr></table>
</td></tr>
<tr><td style="padding:24px;background:#f1efec">
  {foot}
  <p style="margin:0 0 8px;{_FONT};font-size:16px;font-weight:bold;color:#0a2a66">Welbody</p>
  <p style="margin:0;{small}">&copy; {year} Welbody. Hospital management for Sierra Leone.</p>
</td></tr>
</table>
</td></tr></table>
</body></html>"""
    return text, html
