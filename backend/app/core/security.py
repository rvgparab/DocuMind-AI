"""Cryptographic helpers for password hashing, session tokens, and CSRF tokens."""

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timezone

# scrypt parameters (RFC 7914) suitable for local 8 GB DDR4 RAM interactive logins.
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SCRYPT_SALT_BYTES = 16

# Pre-computed dummy hash so failed logins take comparable work even when email is unknown.
_DUMMY_SALT = b"documind-dummy01"
_DUMMY_HASH = hashlib.scrypt(
    b"dummy-password-for-timing-equalization",
    salt=_DUMMY_SALT,
    n=_SCRYPT_N,
    r=_SCRYPT_R,
    p=_SCRYPT_P,
    dklen=_SCRYPT_DKLEN,
)


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime instance to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using scrypt with a random per-password salt."""
    salt = secrets.token_bytes(_SCRYPT_SALT_BYTES)
    derived_key = hashlib.scrypt(
        plain_password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    key_b64 = base64.b64encode(derived_key).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${key_b64}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plain-text password against a stored scrypt hash in constant time."""
    try:
        algorithm, n_str, r_str, p_str, salt_b64, key_b64 = stored_hash.split("$")
        if algorithm != "scrypt":
            return False
        n = int(n_str)
        r = int(r_str)
        p = int(p_str)
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected_key = base64.b64decode(key_b64.encode("ascii"))
    except (ValueError, TypeError):
        return False

    candidate_key = hashlib.scrypt(
        plain_password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected_key),
    )
    return hmac.compare_digest(candidate_key, expected_key)


def run_dummy_password_check(plain_password: str) -> None:
    """Perform constant-effort scrypt work when an account email does not exist."""
    candidate = hashlib.scrypt(
        plain_password.encode("utf-8"),
        salt=_DUMMY_SALT,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    hmac.compare_digest(candidate, _DUMMY_HASH)


def generate_opaque_token(num_bytes: int = 32) -> str:
    """Generate a high-entropy URL-safe random token for sessions or CSRF."""
    return secrets.token_urlsafe(num_bytes)


def hash_token(raw_token: str) -> str:
    """Hash a raw session or CSRF token with SHA-256 before storing in SQLite."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(first: str, second: str) -> bool:
    """Compare two strings in constant time to prevent timing side-channels."""
    return hmac.compare_digest(first.encode("utf-8"), second.encode("utf-8"))
