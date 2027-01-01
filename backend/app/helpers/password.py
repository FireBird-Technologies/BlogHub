"""Password hashing and policy for email + password sign-in (same rules as Blog2Video).

Argon2id via argon2-cffi rather than bcrypt, which silently truncates input at 72
bytes. Argon2 keeps its parameters inside the encoded hash, so the cost can be raised
later and old hashes upgraded on next sign-in through ``needs_rehash``.

Policy: at least 8 characters, one capital letter, one character that is not a letter
or digit. It is checked only where a password is SET, never at sign-in, so tightening
it can never lock an existing user out.
"""
from __future__ import annotations

import asyncio
import re

from argon2 import PasswordHasher
from argon2.exceptions import HashingError, InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, status

MIN_PASSWORD_LENGTH = 8
# An upper bound on KDF input so a huge body can't be used to burn CPU. Rejected, not
# truncated.
MAX_PASSWORD_LENGTH = 256

_UPPERCASE_RE = re.compile(r"[A-Z]")
_SPECIAL_RE = re.compile(r"[^A-Za-z0-9]")

# OWASP's 19 MiB profile: the API runs on a small instance and the memory cost is paid
# per concurrent verification.
_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)

# Verified against on "no such account" so that path takes as long as a wrong password
# and the login endpoint doesn't reveal which addresses exist.
_DUMMY_HASH = _hasher.hash("bloghub-nonexistent-account-timing-equalizer")

_POLICY_MESSAGES = {
    "password_too_short": f"Use at least {MIN_PASSWORD_LENGTH} characters.",
    "password_too_long": f"Use at most {MAX_PASSWORD_LENGTH} characters.",
    "password_needs_uppercase": "Include at least one capital letter.",
    "password_needs_special": "Include at least one symbol, such as ! or #.",
}


def _policy_error(code: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={"code": code, "message": _POLICY_MESSAGES[code]},
    )


def validate_password(password: str) -> None:
    """Raise 422 with a specific code if ``password`` breaks the policy."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise _policy_error("password_too_short")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise _policy_error("password_too_long")
    if not _UPPERCASE_RE.search(password):
        raise _policy_error("password_needs_uppercase")
    if not _SPECIAL_RE.search(password):
        raise _policy_error("password_needs_special")


def _verify_sync(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        _dummy_sync()
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def _dummy_sync() -> None:
    try:
        _hasher.verify(_DUMMY_HASH, "")
    except (VerifyMismatchError, InvalidHashError, VerificationError, HashingError):
        pass


# Argon2 is CPU-bound, so every call runs in a worker thread: on the event loop it
# would stall every other request for the length of the hash.


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    """False for a mismatch, a missing hash (a Google account) or a corrupt hash."""
    return await asyncio.to_thread(_verify_sync, password, password_hash)


async def verify_password_dummy() -> None:
    await asyncio.to_thread(_dummy_sync)


def needs_rehash(password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False
