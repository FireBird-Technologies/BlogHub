"""Follow up with users who open "Feature your publication" but don't book.

Opening the booking modal (or starting a Stripe checkout) records a `FeaturedIntent`.
Run from the scheduler's hourly tick:

- `send_follow_ups`: for every cycle opened more than FOLLOW_UP_AFTER ago with no paid
  booking since, email the user once about what featuring gets them, and mark the
  cycle followed up. A booking paid in the window marks it completed instead.
- `send_admin_digest`: once a day, email the admin (FEATURE_NOTIFY_EMAIL) the list of
  everyone who opened it and didn't finish since the last digest.

A user gets at most one benefits email per COOLDOWN: opening the modal again inside
it doesn't start a new cycle. The benefits email is promotional, so it skips anyone who
unsubscribed. They still appear in the admin list, which is internal.
Each row is stamped and committed right after its send, so a crash mid-batch never
emails anyone twice.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.helpers.auth import create_unsubscribe_token
from app.helpers.email import send_abandoned_feature_digest, send_feature_benefits_email
from app.helpers.featured_reminder import MORNING_HOUR_UTC
from app.helpers.users import is_mailable
from app.models.featured_intent import FeaturedIntent
from app.models.featured_slot import FeaturedSlot

logger = logging.getLogger(__name__)

FOLLOW_UP_AFTER = timedelta(hours=4)
COOLDOWN = timedelta(days=30)


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def record_open(db: AsyncSession, user_id: uuid.UUID, *, checkout: bool = False) -> None:
    """Note that `user_id` opened the feature modal (or started checkout).

    Starts a new cycle unless one is still open, or was followed up inside COOLDOWN.
    """
    now = _now()
    row = (
        await db.execute(select(FeaturedIntent).where(FeaturedIntent.user_id == user_id))
    ).scalar_one_or_none()
    if row is None:
        await db.execute(
            pg_insert(FeaturedIntent)
            .values(
                id=uuid.uuid4(),
                user_id=user_id,
                opened_at=now,
                last_opened_at=now,
                checkout_started_at=now if checkout else None,
            )
            .on_conflict_do_nothing(index_elements=["user_id"])
        )
        await db.commit()
        return

    row.last_opened_at = now
    resolved_at = row.completed_at or row.followed_up_at
    if resolved_at is not None and (row.completed_at is not None or now - resolved_at >= COOLDOWN):
        # Previous cycle is over (booked, or the cooldown has passed): start a new one.
        row.opened_at = now
        row.checkout_started_at = None
        row.completed_at = None
        row.followed_up_at = None
        row.nudge_sent = None
        row.admin_notified_at = None
    if checkout and row.followed_up_at is None and row.checkout_started_at is None:
        row.checkout_started_at = now
    await db.commit()


async def _has_paid_since(db: AsyncSession, user_id: uuid.UUID, since: datetime) -> bool:
    result = await db.execute(
        select(FeaturedSlot.id)
        .where(
            and_(
                FeaturedSlot.user_id == user_id,
                FeaturedSlot.paid_at.is_not(None),
                FeaturedSlot.paid_at >= since,
            )
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def send_follow_ups(db: AsyncSession) -> dict:
    now = _now()
    rows = (
        await db.execute(
            select(FeaturedIntent)
            .options(selectinload(FeaturedIntent.user))
            .where(
                and_(
                    FeaturedIntent.opened_at <= now - FOLLOW_UP_AFTER,
                    FeaturedIntent.completed_at.is_(None),
                    FeaturedIntent.followed_up_at.is_(None),
                )
            )
        )
    ).scalars().all()

    sent = completed = 0
    for row in rows:
        if await _has_paid_since(db, row.user_id, row.opened_at):
            row.completed_at = now
            await db.commit()
            completed += 1
            continue

        user = row.user
        mail_ok = is_mailable(user) and bool(user.subscribed_only)
        delivered = False
        if mail_ok:
            try:
                delivered = await send_feature_benefits_email(
                    to_email=user.email,
                    author_name=user.name,
                    unsubscribe_token=create_unsubscribe_token(user.id),
                )
            except Exception:  # noqa: BLE001
                # Unexpected: leave the row as it is so the next tick retries it.
                logger.exception("Feature benefits email failed for intent %s", row.id)
                continue
        row.followed_up_at = now
        row.nudge_sent = delivered
        await db.commit()
        sent += int(delivered)

    return {"follow_ups_sent": sent, "completed": completed}


async def send_admin_digest(db: AsyncSession) -> dict:
    """Once a day, list for the admin everyone who didn't finish since the last digest."""
    now = _now()
    # Only the one hourly tick that lands in the morning hour sends, so it's one digest
    # a day. A missed tick (e.g. a deploy) just rolls the rows into the next day's list.
    if now.hour != MORNING_HOUR_UTC:
        return {"listed": 0}
    rows = (
        await db.execute(
            select(FeaturedIntent)
            .options(selectinload(FeaturedIntent.user))
            .where(
                and_(
                    FeaturedIntent.followed_up_at.is_not(None),
                    FeaturedIntent.admin_notified_at.is_(None),
                )
            )
            .order_by(FeaturedIntent.opened_at)
        )
    ).scalars().all()
    if not rows:
        return {"listed": 0}

    entries = [
        {
            "name": r.user.name if r.user else None,
            "email": r.user.email if r.user else None,
            "opened_at": r.opened_at,
            "checkout_started": r.checkout_started_at is not None,
            "nudge_sent": bool(r.nudge_sent),
        }
        for r in rows
    ]
    if not await send_abandoned_feature_digest(entries):
        return {"listed": 0}  # retried next tick
    for r in rows:
        r.admin_notified_at = now
    await db.commit()
    return {"listed": len(rows)}
