"""
Small helper for encrypting broker API secrets at rest using Fernet
(symmetric, authenticated encryption from the `cryptography` package).

This protects stored credentials from casual database access/leaks, but it
is not a substitute for proper secrets management in a real deployment
(e.g. a managed secrets vault + per-tenant keys + key rotation).
"""

from cryptography.fernet import Fernet
from django.conf import settings


def _get_fernet() -> Fernet:
    key = settings.FIELD_ENCRYPTION_KEY
    if isinstance(key, str):
        key = key.encode()
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    return _get_fernet().decrypt(ciphertext.encode()).decode()
