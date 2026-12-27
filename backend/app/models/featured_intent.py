import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class FeaturedIntent(Base):
    """A signed-in user opened "Feature your publication" (the booking modal).

    One row per user. `opened_at` starts a follow-up cycle: if no paid booking was
    created within FOLLOW_UP_AFTER of it, the user gets one "why feature" email and
    goes into the admin's daily list of people who didn't finish (see
    app/helpers/featured_intent.py). Opening again while a cycle is in its cooldown
    only moves `last_opened_at`, so nobody gets the same pitch twice in a month.

    Abandoned Stripe checkouts are covered by this too: checkout is started from the
    modal, and its 30-minute hold has long lapsed by the time the follow-up is due.
    """

    __tablename__ = "featured_intents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    # Start of the current cycle (first open since the last one was resolved).
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )
    last_opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    # Set when they went on to Stripe checkout in this cycle (for the admin list).
    checkout_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The cycle is resolved once one of these is set: they booked, or we followed up.
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    followed_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    # Whether the benefits email actually went out (False: unsubscribed / deleted).
    nudge_sent: Mapped[bool | None] = mapped_column(nullable=True)
    admin_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship("User")  # noqa: F821
