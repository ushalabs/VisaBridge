"""Field-level encryption, token hashing and identifier masking."""
import base64
import hashlib
import hmac
import secrets

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

# Deterministic development-only key so local data survives restarts. Never used outside dev/test
# because get_settings() refuses to start staging/production without VB_FIELD_ENCRYPTION_KEY.
_DEV_KEY = base64.urlsafe_b64encode(hashlib.sha256(b"visabridge-dev-only-key").digest())


def _fernet() -> Fernet:
    key = get_settings().field_encryption_key
    return Fernet(key.encode() if key else _DEV_KEY)


def encrypt(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def constant_time_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def mask(value: str | None, keep: int = 4) -> str | None:
    if not value:
        return None
    return "•" * max(len(value) - keep, 3) + value[-keep:]
