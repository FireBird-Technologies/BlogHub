"""Short-lived one-time codes for built-in email + password sign-in.

Ported from Blog2Video. Two purposes share one table:

- SIGNUP: issued by /auth/email/register/start. Holds the password the user typed,
  already hashed, until the code is verified. A pending signup lives here and not as
  an inactive users row because is_active=False already means "self-deleted, offer
  reactivation" and users.email is unique, so an abandoned signup parked there would
  squat the address. The invariant: a row in users is always a verified account.
- PASSWORD_RESET: issued by /auth/password/forgot/start for an account that exists.
"""
import enum
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class VerificationPurpose(str, enum.Enum):
    """What a code authorizes. Scoped so a signup code can't be replayed as a reset."""

    SIGNUP = "signup"
    PASSWORD_RESET = "password_reset"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class EmailVerificationCode(Base):
    __tablename__ = "email_verification_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Not a foreign key: for SIGNUP no user exists yet, by design.
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    # sha256 hex of the 6-digit code, not a password hash: with only 10^6 values a slow
    # KDF buys nothing offline. The 5-attempt burn and 10-minute expiry are the defence.
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # SIGNUP only: what becomes users.password_hash / users.name on verification.
    pending_password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    pending_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # Drives the resend cooldown. Kept in the DB (not the in-process limiter) so it
    # holds across workers and restarts.
    last_sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

    # Not unique on purpose: issuing deletes earlier rows for the same (email, purpose)
    # first, so at most one is live, and a unique index would turn a double-submit into a 500.
    __table_args__ = (
        Index("ix_email_verification_codes_email_purpose", "email", "purpose"),
    )
