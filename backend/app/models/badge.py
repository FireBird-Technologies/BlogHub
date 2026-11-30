import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

BADGE_TYPES = ("featured", "day", "month")


class Badge(Base):
    """An award earned by a publication — shareable as an image, iframe or snippet.

    - ``featured``: the publication's paid feature run went live. One per slot.
    - ``day``: #1 publication submitted on a given UTC day (``period_start`` = that day).
    - ``month``: #1–#3 publication submitted in a category during a calendar month
      (``period_start`` = the 1st, ``rank`` 1–3, ``category`` set).

    Badges are immutable once awarded, which is what lets the rendered images be cached
    forever. The unique constraints make every award job idempotent.

    The one exception is revocation: resubmitting a publication (anything that resets
    its ``created_at``) sets ``revoked_at`` on its day/month badges. A revoked badge is
    hidden everywhere, but its row stays so the slot counts as awarded and is never
    handed to the runner-up.
    """

    __tablename__ = "badges"
    __table_args__ = (
        # One #N per (type, period, category). Postgres treats NULL categories as
        # distinct, so day/featured uniqueness is enforced by the two constraints below.
        UniqueConstraint("type", "period_start", "category", "rank", name="uq_badge_slot"),
        UniqueConstraint("type", "publication_id", "period_start", name="uq_badge_pub_period"),
        UniqueConstraint("featured_slot_id", name="uq_badge_featured_slot"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publication_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("publications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    rank: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    category: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    period_start: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    featured_slot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("featured_slots.id", ondelete="SET NULL"), nullable=True
    )
    # Engagement snapshot at award time, shown in the award email.
    upvote_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    comment_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    # NULL = the award email is still owed; the hourly tick retries until it's sent.
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set when the publication was resubmitted after winning (day/month only).
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    publication = relationship("Publication", lazy="raise")
    user = relationship("User", lazy="raise")
