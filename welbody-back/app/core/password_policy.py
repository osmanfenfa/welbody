"""
Password rules for every account (signup, new staff, password change).

Follows NIST SP 800-63B: length matters more than character classes. A password must
be 10-128 characters, must not be a commonly used password or a simple pattern, and must
not contain the username or hospital name.
"""
import re
from typing import Iterable, Optional

MIN_LENGTH = 10
MAX_LENGTH = 128

# The most common passwords in public breach lists, plus local variants.
_COMMON = {
    "password", "password1", "password12", "password123", "password1234", "passw0rd", "p@ssword",
    "p@ssw0rd", "123456", "1234567", "12345678", "123456789", "1234567890", "0123456789",
    "qwerty", "qwerty123", "qwertyuiop", "1q2w3e4r", "1q2w3e4r5t", "abc123", "abcd1234",
    "iloveyou", "admin", "admin123", "admin1234", "administrator", "welcome", "welcome1",
    "welcome123", "letmein", "letmein123", "monkey", "dragon", "football", "baseball",
    "sunshine", "princess", "master", "shadow", "superman", "trustno1", "whatever",
    "changeme", "changeme123", "secret", "secret123", "default", "hospital", "hospital123",
    "doctor", "doctor123", "nurse", "nurse123", "welbody", "welbody123", "sierraleone",
    "freetown", "freetown123", "salone", "salone123", "test", "test1234", "testtest",
    "computer", "internet", "michael", "jennifer", "zaq12wsx", "1qaz2wsx", "aa123456",
    "000000", "111111", "11111111", "121212", "123123", "654321", "666666", "696969",
    "987654321", "88888888", "asdfghjkl", "asdf1234", "zxcvbnm", "q1w2e3r4",
}
_KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "1234567890", "0987654321")


def _normalise(p: str) -> str:
    table = str.maketrans({"@": "a", "4": "a", "3": "e", "1": "i", "!": "i", "0": "o", "$": "s", "5": "s", "7": "t"})
    return p.lower().translate(table)


def _is_pattern(p: str) -> bool:
    low = p.lower()
    if len(set(low)) <= 3:  # aaaaaaaaaa, ababababab
        return True
    if any(low in row * 2 for row in _KEYBOARD_ROWS):  # qwertyuiop, 1234567890
        return True
    steps = {ord(b) - ord(a) for a, b in zip(low, low[1:])}
    return steps in ({1}, {-1})  # abcdefghij


def problems(password: Optional[str], personal: Iterable[Optional[str]] = ()) -> list[str]:
    if not password:
        return ["Enter a password."]
    issues = []
    if len(password) < MIN_LENGTH:
        issues.append(f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        issues.append(f"Use at most {MAX_LENGTH} characters.")
    stripped = re.sub(r"[\d\W_]+$", "", password)  # "Password2024!" -> "Password"
    if (password.lower() in _COMMON or _normalise(password) in _COMMON
            or stripped.lower() in _COMMON or _normalise(stripped) in _COMMON):
        issues.append("This password is too common. Choose something less predictable.")
    elif _is_pattern(password):
        issues.append("Avoid repeated characters and keyboard or alphabet sequences.")
    low = password.lower()
    for word in personal:
        w = (word or "").strip().lower()
        if len(w) >= 4 and w in low:
            issues.append("Do not include your username or the hospital name.")
            break
    return issues


def check(password: Optional[str], personal: Iterable[Optional[str]] = ()) -> None:
    """Raise HTTP 400 with every rule the password breaks."""
    issues = problems(password, personal)
    if issues:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=" ".join(issues))
