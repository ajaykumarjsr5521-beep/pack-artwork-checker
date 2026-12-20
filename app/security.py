"""Passwords and login tokens, using only Python's standard library."""

import hashlib
import hmac
import secrets
import time

from app.config import settings

ITERATIONS = 200_000
TOKEN_HOURS = 12


def hash_password(password: str) -> str:
    """Salted PBKDF2. We store 'salt$hash', never the password."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or "$" not in stored:
        return False
    salt, digest = stored.split("$", 1)
    attempt = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return hmac.compare_digest(attempt, digest)  # constant time, so timing doesn't leak anything


def _sign(message: str) -> str:
    return hmac.new(settings.secret_key.encode(), message.encode(), hashlib.sha256).hexdigest()


def make_token(user_id: int) -> str:
    """'<user id>.<expiry>.<signature>'. Changing any part breaks the signature."""
    message = f"{user_id}.{int(time.time()) + TOKEN_HOURS * 3600}"
    return f"{message}.{_sign(message)}"


def read_token(token: str | None) -> int | None:
    """Returns the user id if the token is genuine and not expired, else None."""
    try:
        user_id, expires, signature = (token or "").split(".")
    except ValueError:
        return None
    if not hmac.compare_digest(_sign(f"{user_id}.{expires}"), signature):
        return None
    if int(expires) < time.time():
        return None
    return int(user_id)
