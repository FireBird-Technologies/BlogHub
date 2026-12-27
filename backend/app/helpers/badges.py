"""Award badges and serialise them.

Three award jobs, all idempotent and run by the hourly scheduler tick:

- ``award_featured_badges`` — a paid, approved featured run whose start date (UTC)
  has arrived gets a "Featured Publication" badge.
- ``award_daily_badges`` — once a UTC day has ended, the top publication *submitted*
  that day (upvotes + comments, newest first on ties) is "Top Blog of the Day".
- ``award_monthly_badges`` — from the 1st, the top 3 publications in each built-in
  category (custom, user-made categories get no badges) by
  *overall* standing (upvotes + comments made before the month ended, whenever the
  publication was submitted) get monthly badges ("Top in Tech for Sep 2026"). A
  publication that stays on top wins again every month.

Every new badge is emailed to the owner (`send_due_badge_emails`). A failed send
leaves ``email_sent_at`` NULL, so the next tick retries it.

Revocation: resubmitting a publication (any action that resets its ``created_at``)
calls `revoke_rank_badges`, which sets ``revoked_at`` on its day badges. Monthly badges
(overall standing doesn't depend on the submission date) and featured badges are kept. Revoked badges are hidden from every read path and never emailed, but
their rows stay, so the award jobs still see the slot as taken and never re-award it
to the runner-up. The publication itself stays eligible: having been resubmitted, it
is ranked for its new day like any fresh submission and can win again.
"""

from __future__ import annotations

import html
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.helpers.badge_render import (
    BADGE_HEIGHT,
    BADGE_WIDTH,
    DESIGN_VERSION,
    SIZES,
    award_label,
    badge_alt_text,
    badge_size,
    badge_texts,
)
from app.helpers.email import _publication_detail_url, send_badge_awarded_notification
from app.helpers.roundups import next_month_start, previous_month_start
from app.helpers.users import is_mailable
from app.models.badge import Badge
from app.models.comment import Comment
from app.models.featured_slot import FeaturedSlot
from app.models.publication import CATEGORIES, Publication
from app.models.upvote import Upvote
from app.schemas.badge import BadgeEmbedOut, BadgeOut, BadgePublicationOut, CurrentBadgesOut
from app.settings import settings

logger = logging.getLogger(__name__)

MONTHLY_BADGE_COUNT = 3
# Frontend sentinel for "Others" (any non-built-in category) — see frontend lib/categoryUrl.ts.
CUSTOM_CATEGORY = "__custom__"
# How many finished UTC days the daily job looks back over, so a few hours of
# scheduler downtime (or a deploy at midnight) never skips a day.
DAILY_LOOKBACK_DAYS = 7
# Award emails only go out for fresh awards. Older ones (e.g. featured runs from
# before badges existed, backfilled on first deploy) get a badge but no email.
EMAIL_FRESHNESS_DAYS = 3


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


# ── awarding ──────────────────────────────────────────────────────────────────


async def _comment_counts(db: AsyncSession, pub_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not pub_ids:
        return {}
    rows = await db.execute(
        select(Comment.publication_id, func.count(Comment.id))
        .where(Comment.publication_id.in_(pub_ids))
        .group_by(Comment.publication_id)
    )
    return {pid: int(n) for pid, n in rows.all()}


async def _insert_badge(db: AsyncSession, **values) -> uuid.UUID | None:
    """Insert one badge, ignoring a conflict with an existing award. Returns its id if new."""
    values.setdefault("id", uuid.uuid4())
    values.setdefault("created_at", datetime.now(timezone.utc))
    stmt = pg_insert(Badge).values(**values).on_conflict_do_nothing().returning(Badge.id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def revoke_rank_badges(db: AsyncSession, publication_id: uuid.UUID) -> int:
    """Revoke a publication's day badges because it is being resubmitted.

    Monthly badges rank overall standing, not the submission date, so they are kept;
    featured badges too. Does not commit (the caller's commit covers it). Returns
    how many badges were revoked.
    """
    result = await db.execute(
        update(Badge)
        .where(Badge.publication_id == publication_id)
        .where(Badge.type == "day")
        .where(Badge.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    return result.rowcount or 0


async def award_featured_badges(db: AsyncSession) -> list[uuid.UUID]:
    today = _utc_today()
    awarded_slot_ids = select(Badge.featured_slot_id).where(Badge.featured_slot_id.is_not(None))
    result = await db.execute(
        select(FeaturedSlot)
        .options(selectinload(FeaturedSlot.publication))
        .where(
            and_(
                FeaturedSlot.status.in_(("paid", "expired")),
                FeaturedSlot.approval_status == "approved",
                FeaturedSlot.paid_at.is_not(None),
                FeaturedSlot.start_date <= today,
                FeaturedSlot.id.notin_(awarded_slot_ids),
            )
        )
    )
    created: list[uuid.UUID] = []
    for slot in result.scalars().all():
        pub = slot.publication
        if pub is None:
            continue
        comments = (await _comment_counts(db, [pub.id])).get(pub.id, 0)
        fresh = slot.start_date >= today - timedelta(days=EMAIL_FRESHNESS_DAYS)
        if new_id := await _insert_badge(
            db,
            publication_id=pub.id,
            user_id=pub.user_id,
            type="featured",
            rank=1,
            category=None,
            period_start=slot.start_date,
            period_end=slot.end_date,
            featured_slot_id=slot.id,
            upvote_count=pub.upvote_count,
            comment_count=comments,
            # Historic runs (before badges existed) are backfilled silently.
            email_sent_at=None if fresh else datetime.now(timezone.utc),
        ):
            created.append(new_id)
    await db.commit()
    return created


async def top_publication_for_utc_day(db: AsyncSession, day: date) -> tuple[Publication, int] | None:
    """The top non-unlisted publication submitted on UTC `day`, with its comment count.

    Same ordering as the dashboard day rank: score (upvotes + comments) desc, then
    newest first, then id.
    """
    cc_sub = (
        select(Comment.publication_id, func.count(Comment.id).label("cnt"))
        .group_by(Comment.publication_id)
        .subquery("cc")
    )
    comments = func.coalesce(cc_sub.c.cnt, 0)
    score = Publication.upvote_count + comments
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    stmt = (
        select(Publication, comments)
        .outerjoin(cc_sub, Publication.id == cc_sub.c.publication_id)
        .where(Publication.created_at >= start)
        .where(Publication.created_at < start + timedelta(days=1))
        .where(Publication.is_unlisted.is_(False))
        .order_by(score.desc(), Publication.created_at.desc(), Publication.id.desc())
        .limit(1)
    )
    row = (await db.execute(stmt)).first()
    return (row[0], int(row[1])) if row else None


async def award_daily_badges(db: AsyncSession, day: date | None = None) -> list[uuid.UUID]:
    """Award Top Blog of the Day for every finished UTC day in the lookback window,
    or — when `day` is given (manual/testing) — for that one day only."""
    today = _utc_today()
    if day is not None:
        if day >= today:
            raise ValueError("That UTC day hasn't finished yet.")
        days = [day]
    else:
        first_day = today - timedelta(days=DAILY_LOOKBACK_DAYS)
        days = [first_day + timedelta(days=i) for i in range((today - first_day).days)]

    # Includes revoked badges on purpose: a slot emptied by a resubmit is never
    # re-awarded to the runner-up.
    existing = await db.execute(
        select(Badge.period_start).where(
            and_(Badge.type == "day", Badge.period_start.in_(days))
        )
    )
    done = {d for (d,) in existing.all()}

    created: list[uuid.UUID] = []
    for d in days:  # only days that have fully ended (UTC)
        if d in done:
            continue
        top = await top_publication_for_utc_day(db, d)
        if top is None:
            continue
        pub, comments = top
        # An explicitly requested day always gets its email (that's what testing wants).
        fresh = day is not None or d >= today - timedelta(days=EMAIL_FRESHNESS_DAYS)
        if new_id := await _insert_badge(
            db,
            publication_id=pub.id,
            user_id=pub.user_id,
            type="day",
            rank=1,
            category=None,
            period_start=d,
            period_end=d,
            upvote_count=pub.upvote_count,
            comment_count=comments,
            email_sent_at=None if fresh else datetime.now(timezone.utc),
        ):
            created.append(new_id)
    await db.commit()
    return created


async def top_overall_for_category(
    db: AsyncSession, category: str, as_of: datetime, limit: int = MONTHLY_BADGE_COUNT
) -> list[tuple[Publication, int, int]]:
    """The top non-unlisted publications in `category` by overall standing at `as_of`.

    Score = upvotes + comments as they stood at `as_of`, whenever the publication was
    submitted. Upvotes start from the stored `upvote_count` (what the site shows and
    ranks by — some upvotes have no row) minus the upvotes recorded since `as_of`.
    Returns (publication, upvotes, comments) as at `as_of`. Ties: newest first, then
    id. Keep in sync with migration 0038.
    """
    up_sub = (
        select(Upvote.publication_id, func.count(Upvote.id).label("cnt"))
        .where(Upvote.created_at >= as_of)
        .group_by(Upvote.publication_id)
        .subquery("up")
    )
    cc_sub = (
        select(Comment.publication_id, func.count(Comment.id).label("cnt"))
        .where(Comment.created_at < as_of)
        .group_by(Comment.publication_id)
        .subquery("cc")
    )
    upvotes = func.greatest(Publication.upvote_count - func.coalesce(up_sub.c.cnt, 0), 0)
    comments = func.coalesce(cc_sub.c.cnt, 0)
    score = upvotes + comments
    stmt = (
        select(Publication, upvotes, comments)
        .outerjoin(up_sub, Publication.id == up_sub.c.publication_id)
        .outerjoin(cc_sub, Publication.id == cc_sub.c.publication_id)
        .where(Publication.category == category)
        .where(Publication.is_unlisted.is_(False))
        # A resubmit moves created_at past as_of, but its earlier activity still counts.
        .where(or_(Publication.created_at < as_of, score > 0))
        .order_by(score.desc(), Publication.created_at.desc(), Publication.id.desc())
        .limit(limit)
    )
    return [(p, int(u), int(c)) for p, u, c in (await db.execute(stmt)).all()]


async def award_monthly_badges(db: AsyncSession, month_start: date | None = None) -> list[uuid.UUID]:
    """Award the top 3 per category by overall standing at the end of `month_start`'s
    month (default: last month)."""
    month_start = (month_start or previous_month_start()).replace(day=1)
    if month_start >= _utc_today().replace(day=1):
        raise ValueError("That month hasn't finished yet.")
    month_end = next_month_start(month_start)
    last_day = month_end - timedelta(days=1)
    as_of = datetime(month_end.year, month_end.month, month_end.day, tzinfo=timezone.utc)

    # Includes revoked badges on purpose: a slot emptied by a resubmit is never
    # re-awarded to the runner-up.
    existing = await db.execute(
        select(Badge.category).where(
            and_(Badge.type == "month", Badge.period_start == month_start)
        ).distinct()
    )
    done_categories = {c for (c,) in existing.all()}

    active = await db.execute(
        # Built-in categories only: user-made (custom) categories never earn badges.
        select(Publication.category)
        .where(Publication.is_unlisted.is_(False), Publication.category.in_(CATEGORIES))
        .distinct()
    )
    created: list[uuid.UUID] = []
    for (category,) in active.all():
        if category in done_categories:
            continue
        top = await top_overall_for_category(db, category, as_of)
        for rank, (pub, upvotes, comments) in enumerate(top, start=1):
            if new_id := await _insert_badge(
                db,
                publication_id=pub.id,
                user_id=pub.user_id,
                type="month",
                rank=rank,
                category=category,
                period_start=month_start,
                period_end=last_day,
                upvote_count=upvotes,
                comment_count=comments,
            ):
                created.append(new_id)
    await db.commit()
    return created


async def send_badge_email(db: AsyncSession, badge: Badge, *, to_email: str | None = None) -> bool:
    """Send (or re-send) one badge's award email. `to_email` overrides the recipient
    (for testing). Marks the badge as emailed on success. Does not commit."""
    owner, pub = badge.user, badge.publication
    if pub is None:
        return False
    if to_email is None and not is_mailable(owner):
        return False
    ok = await send_badge_awarded_notification(
        to_email=to_email or owner.email,
        author_name=getattr(owner, "name", None),
        publication=pub,
        badge=badge,
        badge_info=badge_to_out(badge, pub, owner),
    )
    if ok:
        badge.email_sent_at = datetime.now(timezone.utc)
    return ok


async def send_due_badge_emails(db: AsyncSession, ids: list[uuid.UUID] | None = None) -> int:
    """Send every award email still owed (or only those for `ids`)."""
    q = (
        select(Badge)
        .options(selectinload(Badge.publication), selectinload(Badge.user))
        .where(Badge.email_sent_at.is_(None))
        .where(Badge.revoked_at.is_(None))
        .order_by(Badge.created_at)
        .limit(200)
    )
    if ids is not None:
        if not ids:
            return 0
        q = q.where(Badge.id.in_(ids))
    sent = 0
    for badge in (await db.execute(q)).scalars().all():
        if badge.publication is None or not is_mailable(badge.user):
            # Nobody to tell — mark it handled so it isn't retried forever.
            badge.email_sent_at = datetime.now(timezone.utc)
            continue
        if await send_badge_email(db, badge):
            sent += 1
    await db.commit()
    return sent


async def award_all(db: AsyncSession) -> dict:
    featured = await award_featured_badges(db)
    day = await award_daily_badges(db)
    month = await award_monthly_badges(db)
    emails = await send_due_badge_emails(db)
    return {"featured": len(featured), "day": len(day), "month": len(month), "emails_sent": emails}


async def describe_badges(db: AsyncSession, ids: list[uuid.UUID]) -> list[dict]:
    """Short summaries of the given badges, for the manual award endpoints."""
    if not ids:
        return []
    result = await db.execute(_with_pub().where(Badge.id.in_(ids)).order_by(Badge.type, Badge.category, Badge.rank))
    return [
        {
            "id": str(b.id),
            "type": b.type,
            "rank": b.rank,
            "category": b.category,
            "period_start": b.period_start.isoformat(),
            "publication": b.publication.title if b.publication else None,
            "owner_email": b.user.email if b.user else None,
            "email_sent": b.email_sent_at is not None,
            "page_url": badge_page_url(b.id),
            "png_url": badge_png_url(b.id),
        }
        for b in result.scalars().all()
    ]


# ── URLs, snippets, serialisation ─────────────────────────────────────────────


def _api(path: str) -> str:
    return f"{settings.BACKEND_URL.rstrip('/')}/api{path}"


def badge_page_url(badge_id) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/badges/{badge_id}"


def badge_png_url(badge_id, theme: str = "light", *, size: str = "md", download: bool = False) -> str:
    url = _api(f"/badges/{badge_id}.png?theme={theme}&v={DESIGN_VERSION}")
    if size != "md":
        url += f"&size={size}"
    if download:
        url += "&download=1"
    return url


def badge_embed_url(badge_id, theme: str = "light", size: str = "md") -> str:
    url = _api(f"/badges/{badge_id}/embed?theme={theme}&v={DESIGN_VERSION}")
    if size != "md":
        url += f"&size={size}"
    return url


def badge_link_url(badge, pub) -> str:
    if pub.is_unlisted:
        return badge_page_url(badge.id)
    return _publication_detail_url(pub)


def badge_copy_url(badge_id, fmt: str) -> str:
    """Tiny copy-only page for one embed code (linked from the award email)."""
    return _api(f"/badges/{badge_id}/copy?format={fmt}")


def badge_share_url(badge_id) -> str:
    return _api(f"/badges/{badge_id}/share")


def badge_social_url(badge_id, fmt: str = "landscape", *, download: bool = False) -> str:
    url = _api(f"/badges/{badge_id}/social.png?format={fmt}&v={DESIGN_VERSION}")
    return url + "&download=1" if download else url


def badge_caption(badge, pub) -> str:
    title = pub.title
    if badge.type == "day":
        when = badge.period_start.strftime("%b %d, %Y").replace(" 0", " ")
        return f"🏅 {title} was named Top Blog of the Day on BlogHub ({when})!"
    if badge.type == "month":
        return f"🏅 {title} is {award_label(badge, badge.category or pub.category)} on BlogHub!"
    return f"⭐ {title} is a Featured Publication on BlogHub!"


def badge_hashtags(badge, pub) -> list[str]:
    import re as _re

    tags = ["BlogHub", "Newsletter"]
    category = _re.sub(r"[^A-Za-z0-9]", "", (badge.category or pub.category or "").title())
    if category and category not in tags:
        tags.append(category)
    return tags


def badge_share_targets(badge, pub, share_url: str) -> list[tuple[str, str, str]]:
    """(icon key, label, composer URL) for the share networks — X and LinkedIn only.
    Mirrors the frontend's `badgeShareTargets` so email links and the site post the
    same thing."""
    from urllib.parse import quote as q

    text = f"{badge_caption(badge, pub)} " + " ".join(f"#{t}" for t in badge_hashtags(badge, pub))
    u, t, tu = q(share_url, safe=""), q(text, safe=""), q(f"{text} {share_url}", safe="")
    return [
        ("x", "X", f"https://twitter.com/intent/tweet?text={t}&url={u}"),
        ("linkedin", "LinkedIn", f"https://www.linkedin.com/feed/?shareActive=true&text={tu}"),
    ]


def badge_dimensions(badge, size: str = "md") -> tuple[int, int]:
    return badge_size(badge, SIZES.get(size, 1.0))


def embed_snippets(badge, pub, theme: str = "light", size: str = "md") -> BadgeEmbedOut:
    """Snippets for every platform.

    - iframe: Ghost HTML card, WordPress Custom HTML block, Webflow, Squarespace, plain sites.
    - html (`<a><img>`): beehiiv HTML blocks and newsletters/emails (no email client runs
      iframes), WordPress.com free plans that strip iframes, anywhere else.
    - markdown: Ghost Markdown card, GitHub, docs sites.
    """
    w, h = badge_dimensions(badge, size)
    alt = html.escape(badge_alt_text(badge), quote=True)
    link = html.escape(badge_link_url(badge, pub), quote=True)
    png = html.escape(badge_png_url(badge.id, theme, size=size), quote=True)
    embed = html.escape(badge_embed_url(badge.id, theme, size), quote=True)
    iframe = (
        f'<iframe src="{embed}" width="{w}" height="{h}" title="{alt}" '
        f'style="border:0;overflow:hidden;max-width:100%;" scrolling="no" loading="lazy"></iframe>'
    )
    img = (
        f'<a href="{link}" target="_blank" rel="noopener">'
        f'<img src="{png}" alt="{alt}" width="{w}" height="{h}" style="border:0;max-width:100%;height:auto;" /></a>'
    )
    md = f"[![{badge_alt_text(badge)}]({badge_png_url(badge.id, theme, size=size)})]({badge_link_url(badge, pub)})"
    return BadgeEmbedOut(iframe=iframe, html=img, markdown=md)


def badge_to_out(badge: Badge, pub: Publication, author=None) -> BadgeOut:
    eyebrow, title = badge_texts(badge)  # eyebrow = the small line under the title
    w, h = badge_dimensions(badge)
    return BadgeOut(
        id=badge.id,
        type=badge.type,
        rank=badge.rank,
        category=badge.category,
        period_start=badge.period_start,
        period_end=badge.period_end,
        created_at=badge.created_at,
        eyebrow=eyebrow,
        title=title,
        alt=badge_alt_text(badge),
        link_url=badge_link_url(badge, pub),
        page_url=badge_page_url(badge.id),
        png_url=badge_png_url(badge.id, "light"),
        png_dark_url=badge_png_url(badge.id, "dark"),
        svg_url=_api(f"/badges/{badge.id}.svg?theme=light&v={DESIGN_VERSION}"),
        embed_url=badge_embed_url(badge.id),
        download_url=badge_png_url(badge.id, "light", download=True),
        width=w,
        height=h,
        embed=embed_snippets(badge, pub),
        share_url=badge_share_url(badge.id),
        social_png_url=badge_social_url(badge.id, "landscape"),
        social_square_png_url=badge_social_url(badge.id, "square"),
        social_download_url=badge_social_url(badge.id, "landscape", download=True),
        social_square_download_url=badge_social_url(badge.id, "square", download=True),
        caption=badge_caption(badge, pub),
        hashtags=badge_hashtags(badge, pub),
        publication=BadgePublicationOut(
            id=pub.id,
            title=pub.title,
            url=pub.url,
            image_url=pub.image_url,
            image_position=pub.image_position,
            image_scale=pub.image_scale,
            category=pub.category,
            is_unlisted=pub.is_unlisted,
            author_id=pub.user_id,
            author_name=getattr(author, "name", None),
        ),
    )


def _with_pub():
    """Live (non-revoked) badges with their publication and owner loaded."""
    return (
        select(Badge)
        .options(selectinload(Badge.publication), selectinload(Badge.user))
        .where(Badge.revoked_at.is_(None))
    )


def _serialise(badges) -> list[BadgeOut]:
    return [badge_to_out(b, b.publication, b.user) for b in badges if b.publication is not None]


async def get_badge(db: AsyncSession, badge_id: uuid.UUID) -> Badge | None:
    result = await db.execute(_with_pub().where(Badge.id == badge_id))
    return result.scalar_one_or_none()


async def list_publication_badges(db: AsyncSession, pub_id: uuid.UUID) -> list[BadgeOut]:
    result = await db.execute(
        _with_pub().where(Badge.publication_id == pub_id)
    )
    # Same priority as list rows, so the publication page leads with the same badge.
    return _serialise(sorted(result.scalars().all(), key=_badge_sort_key))


async def list_user_badges(db: AsyncSession, user_id: uuid.UUID) -> list[BadgeOut]:
    """Badges on publications the user currently owns (claims can move ownership)."""
    owned = select(Publication.id).where(Publication.user_id == user_id)
    result = await db.execute(
        _with_pub().where(Badge.publication_id.in_(owned)).order_by(Badge.period_start.desc(), Badge.created_at.desc())
    )
    return _serialise(result.scalars().all())


# Which badge a publication shows when it holds several: Featured, then Month, then Day.
_TYPE_PRIORITY = {"featured": 0, "month": 1, "day": 2}


def _badge_sort_key(b: Badge) -> tuple:
    return (_TYPE_PRIORITY.get(b.type, 9), -b.period_start.toordinal(), b.rank)


async def best_badges_for(db: AsyncSession, pub_ids: list[uuid.UUID]) -> dict[str, BadgeOut]:
    """The single best badge for each publication that has any — what a list row shows.

    Featured beats Month beats Day; within a type the most recent period wins, then
    the better rank.
    """
    if not pub_ids:
        return {}
    result = await db.execute(_with_pub().where(Badge.publication_id.in_(pub_ids)))
    best: dict[uuid.UUID, Badge] = {}
    key = _badge_sort_key
    for b in result.scalars().all():
        cur = best.get(b.publication_id)
        if cur is None or key(b) < key(cur):
            best[b.publication_id] = b
    return {
        str(pid): badge_to_out(b, b.publication, b.user)
        for pid, b in best.items()
        if b.publication is not None
    }


async def get_current_badges(db: AsyncSession, category: str | None) -> CurrentBadgesOut:
    day_row = await db.execute(
        _with_pub().where(Badge.type == "day").order_by(Badge.period_start.desc()).limit(1)
    )
    day = _serialise(day_row.scalars().all())

    latest_month = (
        await db.execute(
            select(func.max(Badge.period_start)).where(
                and_(Badge.type == "month", Badge.revoked_at.is_(None))
            )
        )
    ).scalar_one_or_none()
    month: list[BadgeOut] = []
    if latest_month is not None:
        q = _with_pub().where(and_(Badge.type == "month", Badge.period_start == latest_month))
        if category == CUSTOM_CATEGORY:
            q = q.where(Badge.category.notin_(CATEGORIES))
        elif category:
            q = q.where(Badge.category == category)
        q = q.order_by(Badge.category, Badge.rank)
        month = _serialise((await db.execute(q)).scalars().all())

    return CurrentBadgesOut(day=day[0] if day else None, month_start=latest_month, month=month)


def oembed_payload(badge: Badge, maxwidth: int | None = None) -> dict:
    pub = badge.publication
    size = "md"
    if maxwidth and maxwidth < BADGE_WIDTH:
        size = "sm"
    w, h = badge_dimensions(badge, size)
    return {
        "version": "1.0",
        "type": "rich",
        "provider_name": "BlogHub",
        "provider_url": settings.FRONTEND_URL,
        "title": badge_alt_text(badge),
        "author_name": pub.title if pub else None,
        "author_url": badge_link_url(badge, pub) if pub else None,
        "html": embed_snippets(badge, pub, size=size).iframe,
        "width": w,
        "height": h,
        "thumbnail_url": badge_png_url(badge.id, "light", size=size),
        "thumbnail_width": w,
        "thumbnail_height": h,
        "cache_age": 31536000,
    }


def oembed_discovery_url(badge_id) -> str:
    target = quote(badge_page_url(badge_id), safe="")
    return _api(f"/oembed?url={target}&format=json")
