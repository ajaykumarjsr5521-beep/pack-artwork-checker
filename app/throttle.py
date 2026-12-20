"""Slows down password guessing: after too many failed logins for the same email from the same
address, further attempts are refused for a while (NFR-001).

Kept in memory, which is enough for one server. With several servers this would move to the database or Redis.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from app.config import settings

_failures: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()


def _key(email: str, ip: str) -> str:
    return f"{email.strip().lower()}|{ip}"


def _prune(attempts: deque[float], now: float) -> None:
    while attempts and attempts[0] <= now - settings.login_window_seconds:
        attempts.popleft()


def seconds_blocked(email: str, ip: str) -> int:
    """0 if a login attempt is allowed now, otherwise how many seconds to wait."""
    now = time.monotonic()
    with _lock:
        attempts = _failures[_key(email, ip)]
        _prune(attempts, now)
        if len(attempts) < settings.login_max_failures:
            return 0
        return int(attempts[0] + settings.login_window_seconds - now) + 1


def record_failure(email: str, ip: str) -> None:
    with _lock:
        _failures[_key(email, ip)].append(time.monotonic())


def record_success(email: str, ip: str) -> None:
    with _lock:
        _failures.pop(_key(email, ip), None)


def reset() -> None:
    with _lock:
        _failures.clear()
