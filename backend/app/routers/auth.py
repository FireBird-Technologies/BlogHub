"""Sign-in: Google, plus built-in email + password (ported from Blog2Video).

Email + password: signing up proves the mailbox with a 6-digit emailed code BEFORE
any account exists, and every later sign-in is password-only. A forgotten password is
reset with the same kind of code. Both providers share the identity rules in
helpers/auth.py, so one account per email address holds across them.
"""
import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.helpers import email_verification as verification
from app.helpers import rate_limit
from app.helpers.auth import (
    assert_account_usable,
    create_jwt,
    find_user_by_email,
    get_google_user_from_id_token,
    get_google_user_info,
    normalize_email,
    reactivate_password_user,
    reactivate_user,
    upsert_user,
    wrong_provider_error,
)
from app.helpers.email import send_auth_code_email
from app.helpers.password import (
    hash_password,
    needs_rehash,
    validate_password,
    verify_password,
    verify_password_dummy,
)
from app.models.email_verification import VerificationPurpose

router = APIRouter(tags=["auth"])


class GoogleTokenRequest(BaseModel):
    access_token: str


class GoogleIdTokenRequest(BaseModel):
    id_token: str


class ReactivateRequest(BaseModel):
    """Accepts whichever credential the client used to sign in: a Google token, or an
    email and password."""

    id_token: str | None = None
    access_token: str | None = None
    email: str | None = Field(default=None, max_length=320)
    password: str | None = Field(default=None, max_length=512)


class TokenResponse(BaseModel):
    token: str


@router.post("/auth/google/token", response_model=TokenResponse)
async def google_token_login(
    body: GoogleTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Legacy implicit-flow login: takes a Google access token, hits userinfo,
    upserts the user, returns our JWT. Kept for backwards compatibility with
    older frontend builds; new clients should use /auth/google/id-token.
    """
    try:
        google_user = await get_google_user_info(body.access_token)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not verify Google token: {exc}",
        )

    user = await upsert_user(db, google_user)
    return TokenResponse(token=create_jwt(str(user.id)))


@router.post("/auth/reactivate", response_model=TokenResponse)
async def reactivate_account(
    body: ReactivateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Turn a self-deleted account back on and issue a session. Re-verifies the
    credential (Google token, or email and password) because the user has no valid
    JWT while deactivated.
    """
    if body.email and body.password:
        user = await _authenticate_password(db, request, body.email, body.password)
        user = await reactivate_password_user(db, user)
        return TokenResponse(token=create_jwt(str(user.id)))

    if not body.id_token and not body.access_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sign in again to reactivate your account.",
        )

    try:
        if body.id_token:
            google_user = await get_google_user_from_id_token(body.id_token)
        else:
            google_user = await get_google_user_info(body.access_token)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not verify Google token: {exc}",
        )

    user = await reactivate_user(db, google_user)
    return TokenResponse(token=create_jwt(str(user.id)))


@router.post("/auth/google/id-token", response_model=TokenResponse)
async def google_id_token_login(
    body: GoogleIdTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    GIS / FedCM login: takes the JWT credential issued by Google Identity
    Services, verifies it against Google's tokeninfo endpoint, upserts the
    user, returns our JWT. No popup required, works reliably on mobile.
    """
    try:
        google_user = await get_google_user_from_id_token(body.id_token)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not verify Google ID token: {exc}",
        )

    user = await upsert_user(db, google_user)
    return TokenResponse(token=create_jwt(str(user.id)))


# ─── Email + password ────────────────────────────────────────────────────────

# Deliberately permissive: the emailed code is the real check, since an address that
# can't receive mail never becomes an account.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CODE_RE = re.compile(r"^\d{6}$")


class EmailBody(BaseModel):
    email: str = Field(max_length=320)


class EmailPasswordBody(EmailBody):
    password: str = Field(max_length=512)


class RegisterStartBody(EmailPasswordBody):
    name: str | None = Field(default=None, max_length=256)


class EmailCodeBody(EmailBody):
    code: str = Field(max_length=16)


class ResetCompleteBody(EmailCodeBody):
    new_password: str = Field(max_length=512)


class CodeSentResponse(BaseModel):
    """Acknowledges a code was issued. Carries no account information."""

    status: str = "code_sent"
    expires_in: int = verification.CODE_TTL_SECONDS
    resend_in: int = verification.RESEND_COOLDOWN_SECONDS


def _bad_request(code: str, message: str, http_status: int = status.HTTP_400_BAD_REQUEST):
    return HTTPException(status_code=http_status, detail={"code": code, "message": message})


def _clean_email(raw: str) -> str:
    email = normalize_email(raw)
    if not _EMAIL_RE.match(email):
        raise _bad_request("invalid_email", "Enter a valid email address.")
    return email


def _clean_code(raw: str) -> str:
    code = (raw or "").strip().replace(" ", "")
    if not _CODE_RE.match(code):
        raise _bad_request("code_invalid", "Enter the 6-digit code from the email.")
    return code


def _already_registered() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "email_already_registered",
            "message": "An account with this email already exists. Sign in instead.",
        },
    )


def _invalid_credentials() -> HTTPException:
    # Same body whether the address is unknown or the password is wrong.
    return _bad_request(
        "invalid_credentials",
        "That email and password don't match.",
        http_status=status.HTTP_401_UNAUTHORIZED,
    )


async def _email_available(db: AsyncSession, email: str):
    """Return the existing email account for ``email`` (or None if free).

    Raises 409 wrong_auth_provider when the address is a Google account, before any
    password is hashed or code is sent.
    """
    existing = await find_user_by_email(db, email)
    if existing is not None and (existing.auth_provider or "google") != "email":
        raise wrong_provider_error(existing)
    return existing


async def _send_code(email: str, code: str, purpose: VerificationPurpose) -> None:
    if not await send_auth_code_email(to_email=email, code=code, purpose=purpose.value):
        raise _bad_request(
            "email_send_failed",
            "We couldn't send the email. Please try again in a moment.",
            http_status=status.HTTP_502_BAD_GATEWAY,
        )


async def _authenticate_password(db: AsyncSession, request: Request, raw_email: str, password: str):
    """Verify an email + password, rate-limited per IP and per address.

    Returns the user WITHOUT checking is_active/is_blocked: the caller decides, so a
    deleted account can be reactivated, but only after its password is proven.
    """
    email = _clean_email(raw_email)
    ip_key = rate_limit.client_key(request)
    mail_key = rate_limit.email_key(email)
    rate_limit.login_ip_limiter.check(ip_key)
    rate_limit.login_email_limiter.check(mail_key)

    user = await find_user_by_email(db, email)
    if user is None:
        await verify_password_dummy()
        rate_limit.login_ip_limiter.record_failure(ip_key)
        rate_limit.login_email_limiter.record_failure(mail_key)
        raise _invalid_credentials()
    if (user.auth_provider or "google") != "email":
        raise wrong_provider_error(user)
    if not await verify_password(password, user.password_hash):
        rate_limit.login_ip_limiter.record_failure(ip_key)
        rate_limit.login_email_limiter.record_failure(mail_key)
        raise _invalid_credentials()

    if needs_rehash(user.password_hash):
        user.password_hash = await hash_password(password)
        await db.commit()
    rate_limit.login_ip_limiter.clear(ip_key)
    rate_limit.login_email_limiter.clear(mail_key)
    return user


@router.post("/auth/email/register/start", response_model=CodeSentResponse)
async def email_register_start(
    body: RegisterStartBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Begin signup: email a one-time code. No account exists until it is verified."""
    ip_key = rate_limit.client_key(request)
    rate_limit.register_limiter.check(ip_key)
    email = _clean_email(body.email)

    if await _email_available(db, email) is not None:
        rate_limit.register_limiter.record_failure(ip_key)
        raise _already_registered()

    validate_password(body.password)
    code = await verification.issue_code(
        db,
        email=email,
        purpose=VerificationPurpose.SIGNUP,
        pending_password_hash=await hash_password(body.password),
        pending_name=(body.name or "").strip()[:256] or None,
    )
    await db.commit()
    await _send_code(email, code, VerificationPurpose.SIGNUP)
    return CodeSentResponse()


@router.post("/auth/email/register/verify", response_model=TokenResponse)
async def email_register_verify(
    body: EmailCodeBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Verify the signup code and create the account."""
    from app.helpers.users import generate_unique_tag
    from app.models.user import User

    ip_key = rate_limit.client_key(request)
    rate_limit.verify_limiter.check(ip_key)
    email = _clean_email(body.email)
    code = _clean_code(body.code)

    try:
        row = await verification.consume_code(
            db, email=email, purpose=VerificationPurpose.SIGNUP, code=code
        )
    except HTTPException:
        rate_limit.verify_limiter.record_failure(ip_key)
        raise

    # Someone may have claimed the address while the code was in flight.
    if await _email_available(db, email) is not None:
        raise _already_registered()

    name = row.pending_name or email.split("@")[0]
    user = User(
        google_id=None,
        auth_provider="email",
        password_hash=row.pending_password_hash,
        email=email,
        name=name,
        tag=await generate_unique_tag(db, name),
        avatar_url=None,
    )
    db.add(user)
    await db.delete(row)
    try:
        await db.commit()
    except Exception:
        # Lost a race on the unique email index. Don't adopt the winner's row: its
        # password is a different secret from the one this caller proved.
        await db.rollback()
        raise _already_registered()
    await db.refresh(user)
    rate_limit.verify_limiter.clear(ip_key)
    return TokenResponse(token=create_jwt(str(user.id)))


@router.post("/auth/email/register/resend", response_model=CodeSentResponse)
async def email_register_resend(
    body: EmailBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Resend the pending signup code without asking for the password again."""
    email = _clean_email(body.email)
    mail_key = rate_limit.email_key(email)
    rate_limit.resend_limiter.check(mail_key)

    pending = await verification.pending_signup(db, email)
    if pending is None:
        rate_limit.resend_limiter.record_failure(mail_key)
        raise _bad_request(
            "no_pending_registration", "That signup has expired. Please start again."
        )

    code = await verification.issue_code(
        db,
        email=email,
        purpose=VerificationPurpose.SIGNUP,
        pending_password_hash=pending.pending_password_hash,
        pending_name=pending.pending_name,
    )
    await db.commit()
    await _send_code(email, code, VerificationPurpose.SIGNUP)
    return CodeSentResponse()


@router.post("/auth/email/login", response_model=TokenResponse)
async def email_login(
    body: EmailPasswordBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Sign in with an email and password."""
    user = await _authenticate_password(db, request, body.email, body.password)
    # Blocked / self-deleted get the same 403s as Google sign-in; the client keeps the
    # credential so a deleted account can be reactivated via /auth/reactivate.
    assert_account_usable(user)
    return TokenResponse(token=create_jwt(str(user.id)))


@router.post("/auth/password/forgot/start", response_model=CodeSentResponse)
async def forgot_password_start(
    body: EmailBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Email a password-reset code. Quiet about addresses that have no account."""
    email = _clean_email(body.email)
    ip_key = rate_limit.client_key(request)
    mail_key = rate_limit.email_key(email)
    rate_limit.forgot_ip_limiter.check(ip_key)
    rate_limit.forgot_email_limiter.check(mail_key)

    user = await _email_available(db, email)
    if user is None or user.is_blocked:
        rate_limit.forgot_ip_limiter.record_failure(ip_key)
        return CodeSentResponse()

    code = await verification.issue_code(db, email=email, purpose=VerificationPurpose.PASSWORD_RESET)
    await db.commit()
    await _send_code(email, code, VerificationPurpose.PASSWORD_RESET)
    return CodeSentResponse()


@router.post("/auth/password/forgot/check")
async def forgot_password_check(
    body: EmailCodeBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Validate a reset code without spending it, so a typo is caught before the user
    picks a new password. Wrong guesses still count toward the 5-attempt burn."""
    ip_key = rate_limit.client_key(request)
    rate_limit.verify_limiter.check(ip_key)
    try:
        await verification.check_code(
            db,
            email=_clean_email(body.email),
            purpose=VerificationPurpose.PASSWORD_RESET,
            code=_clean_code(body.code),
        )
    except HTTPException:
        rate_limit.verify_limiter.record_failure(ip_key)
        raise
    return {"status": "code_valid"}


@router.post("/auth/password/forgot/complete", response_model=TokenResponse)
async def forgot_password_complete(
    body: ResetCompleteBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Set a new password with a valid reset code, then sign in."""
    ip_key = rate_limit.client_key(request)
    rate_limit.verify_limiter.check(ip_key)
    email = _clean_email(body.email)
    code = _clean_code(body.code)
    validate_password(body.new_password)

    try:
        await verification.consume_code(
            db, email=email, purpose=VerificationPurpose.PASSWORD_RESET, code=code
        )
    except HTTPException:
        rate_limit.verify_limiter.record_failure(ip_key)
        raise

    user = await _email_available(db, email)
    if user is None:
        raise _invalid_credentials()

    user.password_hash = await hash_password(body.new_password)
    # Any other code for this address (e.g. a stale signup) must not outlive the change.
    await verification.clear_codes(db, email=email)
    await db.commit()
    rate_limit.verify_limiter.clear(ip_key)
    rate_limit.login_email_limiter.clear(rate_limit.email_key(email))

    # The password is changed either way. A self-deleted account then gets the usual
    # 403 account_inactive, and the client reactivates with the new password.
    assert_account_usable(user)
    return TokenResponse(token=create_jwt(str(user.id)))
