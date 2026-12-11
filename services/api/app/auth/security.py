"""Password hashing (Argon2id), TOTP, rate limiting."""
import threading
import time
from collections import defaultdict, deque

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_ph = PasswordHasher()  # argon2-cffi defaults to Argon2id (RFC 9106 low-memory profile)
_DUMMY = _ph.hash("timing-equalizer-not-a-password")


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(hash_: str | None, pw: str) -> bool:
    try:
        return _ph.verify(hash_ or _DUMMY, pw) and hash_ is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_problems(pw: str, email: str = "") -> list[str]:
    problems = []
    if len(pw) < 12:
        problems.append("must be at least 12 characters")
    if len(pw) > 256:
        problems.append("must be at most 256 characters")
    if email and email.split("@")[0].lower() in pw.lower() and len(email.split("@")[0]) >= 4:
        problems.append("must not contain your email name")
    if pw.lower() in {"password1234", "visabridge123", "123456789012"}:
        problems.append("is too common")
    return problems


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="VisaBridge")


def verify_totp(secret: str, code: str, last_counter: int | None) -> int | None:
    """Return the accepted time-step counter, or None. Rejects replay of an already used step."""
    totp = pyotp.TOTP(secret)
    now = time.time()
    for offset in (-1, 0, 1):
        counter = int(now // 30) + offset
        if pyotp.utils.strings_equal(totp.at(counter * 30), code.strip()):
            if last_counter is not None and counter <= last_counter:
                return None
            return counter
    return None


class RateLimiter:
    """In-process sliding window limiter. Single-node staging; documented limitation for scale-out."""

    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_s: float) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self):
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()
