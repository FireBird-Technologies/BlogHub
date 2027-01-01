"""Issue and check the one-time codes for email + password sign-in (from Blog2Video).

The 60-second resend cooldown and the 5-attempt burn are stored in the database, not
the in-process limiter, because they must hold across workers and restarts.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email_verification import EmailVerificationCode, VerificationPurpose

logger = logging.getLogger(__name__)

CODE_LENGTH = 6
CODE_TTL_SECONDS = 10 * 60
MAX_CODE_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
_PURGE_AFTER = timedelta(days=1)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    """Columns are timezone-aware on Postgres; tolerate a naive value from other drivers."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def generate_code() -> str:
    """Six random digits from ``secrets``, kept as a string so a leading zero survives."""
    return f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"


def hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _code_error(code: str, message: str, http_status: int = status.HTTP_400_BAD_REQUEST, **extra):
    return HTTPException(status_code=http_status, detail={"code": code, "message": message, **extra})


async def _active_code(
    db: AsyncSession, email: str, purpose: VerificationPurpose
) -> EmailVerificationCode | None:
    result = await db.execute(
        select(EmailVerificationCode)
        .where(
            EmailVerificationCode.email == email,
            EmailVerificationCode.purpose == purpose.value,
            EmailVerificationCode.used.is_(False),
        )
        .order_by(EmailVerificationCode.created_at.desc(), EmailVerificationCode.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def pending_signup(db: AsyncSession, email: str) -> EmailVerificationCode | None:
    return await _active_code(db, email, VerificationPurpose.SIGNUP)


async def issue_code(
    db: AsyncSession,
    *,
    email: str,
    purpose: VerificationPurpose,
    pending_password_hash: str | None = None,
    pending_name: str | None = None,
) -> str:
    """Replace any live code for (email, purpose) with a fresh one; return the plaintext.

    Raises 429 ``resend_too_soon`` inside the cooldown. The caller commits before
    sending, so the email never carries a code whose row was rolled back.
    """
    now = _now()
    await db.execute(
        delete(EmailVerificationCode)
        .where(EmailVerificationCode.expires_at < now - _PURGE_AFTER)
        .execution_options(synchronize_session=False)
    )

    existing = await _active_code(db, email, purpose)
    if existing is not None:
        elapsed = (now - _aware(existing.last_sent_at)).total_seconds()
        if elapsed < RESEND_COOLDOWN_SECONDS:
            retry_in = max(1, int(RESEND_COOLDOWN_SECONDS - elapsed))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "resend_too_soon",
                    "message": f"Please wait {retry_in} seconds before requesting another code.",
                    "retry_after": retry_in,
                },
                headers={"Retry-After": str(retry_in)},
            )

    await db.execute(
        delete(EmailVerificationCode).where(
            EmailVerificationCode.email == email,
            EmailVerificationCode.purpose == purpose.value,
        )
        .execution_options(synchronize_session=False)
    )

    code = generate_code()
    db.add(
        EmailVerificationCode(
            email=email,
            purpose=purpose.value,
            code_hash=hash_code(code),
            pending_password_hash=pending_password_hash,
            pending_name=pending_name,
            attempts=0,
            expires_at=now + timedelta(seconds=CODE_TTL_SECONDS),
            used=False,
            last_sent_at=now,
            created_at=now,
        )
    )
    await db.flush()
    return code


async def _check(
    db: AsyncSession, *, email: str, purpose: VerificationPurpose, code: str
) -> EmailVerificationCode:
    """Shared by consume/check. Failure paths COMMIT the attempt count before raising,
    or the request's rollback would undo it and the 5-attempt cap would never fire."""
    row = await _active_code(db, email, purpose)
    if row is None:
        raise _code_error("code_invalid", "That code isn't right. Request a new one if it has expired.")

    if _aware(row.expires_at) <= _now():
        await db.delete(row)
        await db.commit()
        raise _code_error("code_expired", "That code has expired. Request a new one.")

    if not hmac.compare_digest(hash_code(code), row.code_hash):
        row.attempts = (row.attempts or 0) + 1
        if row.attempts >= MAX_CODE_ATTEMPTS:
            await db.delete(row)
            await db.commit()
            logger.info("Burned %s code after %d attempts", purpose.value, MAX_CODE_ATTEMPTS)
            raise _code_error(
                "code_attempts_exceeded",
                "Too many wrong codes. Request a new one.",
                http_status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        remaining = MAX_CODE_ATTEMPTS - row.attempts
        await db.commit()
        raise _code_error(
            "code_invalid",
            f"That code isn't right. {remaining} {'try' if remaining == 1 else 'tries'} left.",
            attempts_remaining=remaining,
        )
    return row


async def consume_code(
    db: AsyncSession, *, email: str, purpose: VerificationPurpose, code: str
) -> EmailVerificationCode:
    row = await _check(db, email=email, purpose=purpose, code=code)
    row.used = True
    await db.flush()
    return row


async def check_code(
    db: AsyncSession, *, email: str, purpose: VerificationPurpose, code: str
) -> None:
    """Validate without spending: the reset code still has to authorize the final step.
    Wrong guesses count against the same 5 attempts as consume_code."""
    await _check(db, email=email, purpose=purpose, code=code)


async def clear_codes(db: AsyncSession, *, email: str) -> None:
    """Drop every code for an address, e.g. after its password changes."""
    await db.execute(
        delete(EmailVerificationCode)
        .where(EmailVerificationCode.email == email)
        .execution_options(synchronize_session=False)
    )
