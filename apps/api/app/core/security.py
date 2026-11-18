"""Password hashing (Argon2id) and opaque token hashing utilities."""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_PASSWORD_HASHER = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except VerifyMismatchError:
        return False


def generate_opaque_token(n_bytes: int = 32) -> str:
    """Generate a URL-safe random opaque 256-bit token."""
    return secrets.token_urlsafe(n_bytes)


def hash_token(raw_token: str) -> str:
    """Hash an opaque session or CSRF token with SHA-256."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
