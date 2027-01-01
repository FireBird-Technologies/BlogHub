"""In-process rate limiting for the unauthenticated email-auth endpoints (from Blog2Video).

Per-process state: with several workers the allowance multiplies, and a restart
clears it. That's acceptable for a speed bump in front of Argon2. The limits that
must hold across workers (the resend cooldown and the 5-attempt code burn) live in
the database instead; see helpers/email_verification.py.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from threading import Lock

from fastapi import HTTPException, Request, status


@dataclass(frozen=True)
class RateLimitPolicy:
    max_attempts: int
    lockout_seconds: int
    # Failures stop counting once this long has passed since the last one.
    window_seconds: int


class InProcessRateLimiter:
    """Counts failures only, so someone who types their password right is never throttled."""

    def __init__(self, name: str, policy: RateLimitPolicy) -> None:
        self.name = name
        self.policy = policy
        self._entries: dict[str, dict[str, float]] = {}
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = time.time()
        with self._lock:
            self._sweep(now)
            entry = self._entries.get(key)
            if entry and entry["locked_until"] > now:
                retry_in = max(1, int(entry["locked_until"] - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "code": "too_many_attempts",
                        "message": "Too many attempts. Please wait a few minutes and try again.",
                    },
                    headers={"Retry-After": str(retry_in)},
                )

    def record_failure(self, key: str) -> None:
        now = time.time()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or now - entry["last_seen"] > self.policy.window_seconds:
                entry = {"count": 0.0, "locked_until": 0.0, "last_seen": now}
            entry["count"] += 1
            entry["last_seen"] = now
            if entry["count"] >= self.policy.max_attempts:
                entry["locked_until"] = now + self.policy.lockout_seconds
                entry["count"] = 0.0
            self._entries[key] = entry

    def clear(self, key: str) -> None:
        with self._lock:
            self._entries.pop(key, None)

    def _sweep(self, now: float) -> None:
        # These endpoints face the open internet, so drop dead entries rather than
        # keeping one per IP forever.
        if len(self._entries) < 512:
            return
        stale = [
            k
            for k, e in self._entries.items()
            if e["locked_until"] <= now and now - e["last_seen"] > self.policy.window_seconds
        ]
        for k in stale:
            self._entries.pop(k, None)


def client_key(request: Request) -> str:
    """Best-effort client id, preferring X-Forwarded-For behind the proxy."""
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if fwd:
        return fwd
    return request.client.host if request.client else "unknown"


def email_key(email: str) -> str:
    """Hashed, so the limiter's memory isn't a plaintext list of who tried to sign in."""
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()


_MINUTE = 60
_HOUR = 60 * 60

# Login is limited per IP and per address: per-IP alone lets a botnet stuff one
# account, per-address alone lets one host spray many.
login_ip_limiter = InProcessRateLimiter("login_ip", RateLimitPolicy(10, 15 * _MINUTE, 15 * _MINUTE))
login_email_limiter = InProcessRateLimiter("login_email", RateLimitPolicy(5, 15 * _MINUTE, 15 * _MINUTE))
register_limiter = InProcessRateLimiter("register", RateLimitPolicy(5, _HOUR, _HOUR))
resend_limiter = InProcessRateLimiter("resend", RateLimitPolicy(5, _HOUR, _HOUR))
verify_limiter = InProcessRateLimiter("verify", RateLimitPolicy(20, 15 * _MINUTE, 15 * _MINUTE))
forgot_ip_limiter = InProcessRateLimiter("forgot_ip", RateLimitPolicy(5, _HOUR, _HOUR))
forgot_email_limiter = InProcessRateLimiter("forgot_email", RateLimitPolicy(5, _HOUR, _HOUR))
