"""
Field-level encryption for the most sensitive clinical text (diagnoses, notes, lab results).

Values are encrypted in the application before they reach the database, so a database
dump, a backup or a read-only SQL user sees only ciphertext. Keys come from
FIELD_ENCRYPTION_KEYS (Fernet: AES-128-CBC + HMAC-SHA256). The first key encrypts; every
key decrypts, so a key can be rotated by putting a new one first and re-saving rows.

Stored form: "enc1:" + Fernet token. Values without the prefix are rows written before
encryption was turned on; they are returned as-is and encrypted the next time they are saved
(migration 0006 encrypts the existing rows).
"""
import base64
import hashlib
from functools import lru_cache
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from sqlalchemy.types import Text, TypeDecorator

from app.core.config import settings

PREFIX = "enc1:"


class DecryptionError(RuntimeError):
    """A stored value could not be decrypted with any configured key."""


@lru_cache
def _fernet() -> MultiFernet:
    keys = list(settings.FIELD_ENCRYPTION_KEYS)
    if not keys:
        # Only reachable with ENVIRONMENT=test: a key derived from the JWT secret.
        digest = hashlib.sha256(("field-encryption:" + settings.JWT_SECRET_KEY).encode()).digest()
        keys = [base64.urlsafe_b64encode(digest).decode()]
    return MultiFernet([Fernet(k.encode()) for k in keys])


def encrypt(value: Optional[str]) -> Optional[str]:
    if value is None or value == "" or value.startswith(PREFIX):
        return value
    return PREFIX + _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(value: Optional[str]) -> Optional[str]:
    if not value or not value.startswith(PREFIX):
        return value
    try:
        return _fernet().decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        raise DecryptionError("Encrypted value could not be read: check FIELD_ENCRYPTION_KEYS") from None


def is_encrypted(value: Optional[str]) -> bool:
    return bool(value) and value.startswith(PREFIX)


class EncryptedText(TypeDecorator):
    """A Text column whose contents are encrypted at rest. Not searchable with SQL."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encrypt(value)

    def process_result_value(self, value, dialect):
        return decrypt(value)
