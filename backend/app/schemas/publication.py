import re
import uuid
from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator

from app.helpers.url_normalize import normalize_link_url, normalize_publication_url
from app.schemas.user import UserOut
from app.models.publication import normalize_category
from app.schemas.badge import BadgeOut

_INVITE_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# How many addresses one submission may carry. Not an abuse control — it keeps a
# single request (and the sequential sends behind it) bounded.
MAX_INVITE_EMAILS = 10

MAX_ADDITIONAL_LINKS = 5
MAX_SOCIAL_LINKS = 8
# image_url may be a base64 data URI from an in-app upload (resized client-side), so
# it can be far longer than a plain URL. Cap it so a huge payload can't be stored.
# ~1.5 MB of data-URL text ≈ a ~1.1 MP JPEG, comfortably above the 1128px banner cap.
MAX_IMAGE_LENGTH = 1_500_000


def _check_image_length(v: str | None) -> str | None:
    if v is not None and len(v) > MAX_IMAGE_LENGTH:
        raise ValueError("Image is too large; please use a smaller image.")
    return v


def check_image_position(v: str | None) -> str | None:
    """Validate a CSS object-position value (e.g. "50% 30%"). Kept short and simple
    so it can't be abused to inject arbitrary CSS."""
    if v is None:
        return v
    s = v.strip()
    if not s:
        return None
    if len(s) > 32:
        raise ValueError("Invalid image position.")
    return s


# Zoom bounds for the thumbnail crop. 1.0 = fit (no zoom); cap keeps the transform sane.
MIN_IMAGE_SCALE = 1.0
MAX_IMAGE_SCALE = 5.0


def check_image_scale(v: float | None) -> float | None:
    """Clamp the zoom factor into [1, 5]; null stays null (treated as 1)."""
    if v is None:
        return v
    return max(MIN_IMAGE_SCALE, min(MAX_IMAGE_SCALE, float(v)))


class SocialLinkIn(BaseModel):
    label: str
    url: AnyHttpUrl

    @field_validator("label")
    @classmethod
    def label_ok(cls, v: str) -> str:
        s = v.strip()
        if not s or len(s) > 64:
            raise ValueError("label must be 1–64 characters")
        return s


class _PublicationWritableFields(BaseModel):
    """Shared shape for create and full update."""

    url: str
    title: str
    description: str | None = None
    image_url: str | None = None
    image_position: str | None = None
    image_scale: float | None = None
    category: str
    tags: list[str] = []
    additional_links: list[AnyHttpUrl] = []
    social_links: list[SocialLinkIn] = []

    @field_validator("url")
    @classmethod
    def normalize_url(cls, v: str) -> str:
        canonical = normalize_publication_url(v)
        if not canonical:
            raise ValueError("url must be a valid site URL")
        return canonical

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        return normalize_category(v)

    @field_validator("image_url")
    @classmethod
    def check_image(cls, v: str | None) -> str | None:
        return _check_image_length(v)

    @field_validator("image_position")
    @classmethod
    def check_position(cls, v: str | None) -> str | None:
        return check_image_position(v)

    @field_validator("image_scale")
    @classmethod
    def check_scale(cls, v: float | None) -> float | None:
        return check_image_scale(v)

    @field_validator("additional_links")
    @classmethod
    def cap_additional(cls, v: list) -> list:
        if len(v) > MAX_ADDITIONAL_LINKS:
            raise ValueError(f"at most {MAX_ADDITIONAL_LINKS} additional links")
        return v

    @field_validator("social_links")
    @classmethod
    def cap_social(cls, v: list) -> list:
        if len(v) > MAX_SOCIAL_LINKS:
            raise ValueError(f"at most {MAX_SOCIAL_LINKS} social links")
        return v


class PublicationCreate(_PublicationWritableFields):
    pass


class PublicationUpdate(_PublicationWritableFields):
    """Owner-only full replace of editable fields (same body as create)."""

    @field_validator("url")
    @classmethod
    def normalize_url(cls, v: str) -> str:
        # Don't collapse to the base site here: whether to shorten depends on the
        # target publication's is_unlisted flag, which the schema can't see. The
        # update route applies the correct normalizer (link vs publication). We
        # only validate that it's a well-formed URL and keep the full path intact.
        canonical = normalize_link_url(v)
        if not canonical:
            raise ValueError("url must be a valid URL")
        return canonical


class PublicationFromLinkCreate(BaseModel):
    """Create (or reuse) an unlisted publication to back a featured slot, from an
    arbitrary URL the buyer wants to advertise — not a normal public submission, so
    no additional_links/social_links (kept minimal for a quick review step)."""

    url: str
    title: str
    description: str | None = None
    image_url: str | None = None
    image_position: str | None = None
    image_scale: float | None = None
    category: str
    tags: list[str] = []

    @field_validator("url")
    @classmethod
    def normalize_url(cls, v: str) -> str:
        # Unlike a publication submission, keep the full path — this may be a
        # specific product/article/landing page, not a site's homepage.
        canonical = normalize_link_url(v)
        if not canonical:
            raise ValueError("url must be a valid URL")
        return canonical

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        return normalize_category(v)

    @field_validator("image_url")
    @classmethod
    def check_image(cls, v: str | None) -> str | None:
        return _check_image_length(v)

    @field_validator("image_position")
    @classmethod
    def check_position(cls, v: str | None) -> str | None:
        return check_image_position(v)

    @field_validator("image_scale")
    @classmethod
    def check_scale(cls, v: float | None) -> float | None:
        return check_image_scale(v)


class SocialLinkOut(BaseModel):
    label: str
    url: str


class PublicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    title: str
    description: str | None
    image_url: str | None
    image_position: str | None = None
    image_scale: float | None = None
    category: str
    tags: list[str]
    additional_links: list[str] = []
    social_links: list[SocialLinkOut] = []
    upvote_count: int
    comment_count: int = 0
    rank: int | None = None
    is_upvoted: bool = False
    is_verified: bool = False
    # Created from an arbitrary link for a featured slot rather than a normal
    # submission — has no reachable public detail page, so the frontend should not
    # offer a "View details" link for it.
    is_unlisted: bool = False
    verified_at: datetime | None = None
    my_claim_status: str = "none"  # none | pending | rejected
    created_at: datetime
    author: UserOut
    #: The publication's headline award (Featured > Month > Day), sent with list
    #: responses so rows render with their badge in one request.
    badge: BadgeOut | None = None


class PaginatedPublications(BaseModel):
    items: list[PublicationOut]
    next_cursor: str | None
    total: int


class UpvoteResponse(BaseModel):
    upvote_count: int
    is_upvoted: bool


class ResubmitRequiredResponse(BaseModel):
    requires_claim: bool = True
    publication_id: uuid.UUID


class PublicationInviteIn(BaseModel):
    """Addresses to invite to a publication, from the share modal."""

    emails: list[str] = Field(min_length=1, max_length=MAX_INVITE_EMAILS)

    @field_validator("emails")
    @classmethod
    def valid_emails(cls, v: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in v:
            s = (raw or "").strip().lower()
            if not s:
                continue
            if len(s) > 254 or not _INVITE_EMAIL_RE.match(s):
                raise ValueError(f"'{raw}' is not a valid email address")
            # Typing the same address twice should send once, not twice.
            if s in seen:
                continue
            seen.add(s)
            cleaned.append(s)
        if not cleaned:
            raise ValueError("at least one email address is required")
        return cleaned


class PublicationInviteOut(BaseModel):
    sent: list[str]
    failed: list[str]
