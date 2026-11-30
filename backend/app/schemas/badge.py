import uuid
from datetime import date, datetime

from pydantic import BaseModel


class BadgePublicationOut(BaseModel):
    id: uuid.UUID
    title: str
    url: str
    image_url: str | None = None
    image_position: str | None = None
    image_scale: float | None = None
    category: str
    is_unlisted: bool = False
    author_id: uuid.UUID
    author_name: str | None = None


class BadgeEmbedOut(BaseModel):
    """Ready-to-paste snippets. Each platform accepts a different subset — see
    `helpers/badges.embed_snippets`."""

    iframe: str
    html: str
    markdown: str


class BadgeOut(BaseModel):
    id: uuid.UUID
    type: str  # featured | day | month
    rank: int
    category: str | None = None
    period_start: date
    period_end: date
    created_at: datetime
    eyebrow: str
    title: str
    alt: str
    #: Where the badge links to: the publication's BlogHub page (or the badge page for
    #: link-only featured publications, which have no public detail page).
    link_url: str
    page_url: str
    png_url: str
    png_dark_url: str
    svg_url: str
    embed_url: str
    download_url: str
    width: int
    height: int
    embed: BadgeEmbedOut
    #: Link to post on social media: a server-rendered page whose Open Graph / Twitter
    #: card is the badge, which then redirects people to the badge page.
    share_url: str
    #: 1200×630 card (link previews, X, LinkedIn, Facebook) and 1080×1080 (Instagram).
    social_png_url: str
    social_square_png_url: str
    social_download_url: str
    social_square_download_url: str
    #: Pre-written post text (without hashtags or the link).
    caption: str
    hashtags: list[str]
    publication: BadgePublicationOut


class CurrentBadgesOut(BaseModel):
    #: Most recent Top Blog of the Day, if any.
    day: BadgeOut | None = None
    #: Month the `month` list belongs to (1st of month), if any month badges exist.
    month_start: date | None = None
    #: That month's top 3 for the requested category (or every category when unfiltered).
    month: list[BadgeOut] = []


class AwardBadgesOut(BaseModel):
    featured: int
    day: int
    month: int
    emails_sent: int
