"""Public badge endpoints: images (PNG/SVG), the iframe embed page, oEmbed, and lists.

Everything served here is designed to be hot-linked from other sites (Ghost, beehiiv,
WordPress, newsletters), so it is unauthenticated, framable and long-cached — badges
never change once awarded.
"""

import html
import json
import re
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from starlette.concurrency import run_in_threadpool

from app.helpers.badge_render import (
    SOCIAL_FORMATS,
    THEMES,
    render_badge_png,
    render_badge_svg,
    render_social_card_png,
    social_meta_line,
)
from app.helpers.badges import (
    award_all,
    award_daily_badges,
    award_featured_badges,
    award_monthly_badges,
    best_badges_for,
    describe_badges,
    send_badge_email,
    send_due_badge_emails,
    badge_dimensions,
    badge_caption,
    badge_link_url,
    embed_snippets,
    badge_page_url,
    badge_png_url,
    badge_share_url,
    badge_social_url,
    badge_to_out,
    get_badge,
    get_current_badges,
    list_publication_badges,
    list_user_badges,
    oembed_discovery_url,
    oembed_payload,
)
from app.helpers.badge_render import badge_alt_text
from app.helpers.badges import CUSTOM_CATEGORY
from app.models.publication import normalize_category
from app.schemas.badge import AwardBadgesOut, BadgeOut, CurrentBadgesOut
from app.settings import settings

router = APIRouter(tags=["badges"])

# Badges are immutable, so images can be cached for a year everywhere.
_IMMUTABLE = "public, max-age=31536000, immutable"
# Hot-linkable and framable from any site.
_EMBED_HEADERS = {
    "Cache-Control": _IMMUTABLE,
    "Access-Control-Allow-Origin": "*",
    "Cross-Origin-Resource-Policy": "cross-origin",
    "Content-Security-Policy": "frame-ancestors *",
}

_SIZE = Query(default="md", pattern="^(sm|md|lg)$")
_THEME = Query(default="light", pattern="^(light|dark)$")


async def _load(db: AsyncSession, badge_id: uuid.UUID):
    badge = await get_badge(db, badge_id)
    if badge is None or badge.publication is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Badge not found")
    return badge


def _filename(badge) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", badge_alt_text(badge).lower()).strip("-")[:80]
    return f"{base or 'bloghub-badge'}.png"


# ── images & embeds (declared before /badges/{badge_id} so the suffixes match first) ──


@router.get("/badges/{badge_id}.png")
async def badge_png(
    badge_id: uuid.UUID,
    theme: str = _THEME,
    size: str = _SIZE,
    download: bool = False,
    db: AsyncSession = Depends(get_db),
):
    badge = await _load(db, badge_id)
    headers = dict(_EMBED_HEADERS)
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{_filename(badge)}"'
    return Response(render_badge_png(badge, theme, size), media_type="image/png", headers=headers)


@router.get("/badges/{badge_id}.svg")
async def badge_svg(badge_id: uuid.UUID, theme: str = _THEME, db: AsyncSession = Depends(get_db)):
    badge = await _load(db, badge_id)
    return Response(render_badge_svg(badge, theme), media_type="image/svg+xml", headers=_EMBED_HEADERS)


_FORMAT = Query(default="landscape", pattern="^(landscape|square)$")


@router.get("/badges/{badge_id}/social.png")
async def badge_social_png(
    badge_id: uuid.UUID,
    format: str = _FORMAT,
    download: bool = False,
    db: AsyncSession = Depends(get_db),
):
    """Social card: the medal + publication title (no cover). 1200×630 (link previews,
    X, LinkedIn, Facebook) or 1080×1080 (Instagram and other image-first networks)."""
    badge = await _load(db, badge_id)
    png = await run_in_threadpool(render_social_card_png, badge, badge.publication, format)
    headers = dict(_EMBED_HEADERS)
    if download:
        headers["Content-Disposition"] = (
            f'attachment; filename="{_filename(badge).removesuffix(".png")}-{format}.png"'
        )
    return Response(png, media_type="image/png", headers=headers)


@router.get("/badges/{badge_id}/share", response_class=HTMLResponse)
async def badge_share_page(badge_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """The link people post on social media. Crawlers (X, LinkedIn, Facebook, WhatsApp,
    Slack, Discord, iMessage…) don't run the SPA's JS, so this server-rendered page
    carries the Open Graph / Twitter card tags, then sends humans to the badge page."""
    badge = await _load(db, badge_id)
    pub = badge.publication
    esc = lambda v: html.escape(v, quote=True)  # noqa: E731
    title = esc(f"{pub.title} — {badge_alt_text(badge).split(' (')[0]}")
    description = esc(f"{badge_caption(badge, pub)} {social_meta_line(badge, pub)}.")
    image = esc(badge_social_url(badge.id, "landscape"))
    w, h = SOCIAL_FORMATS["landscape"]
    target = esc(badge_page_url(badge.id))
    share = esc(badge_share_url(badge.id))
    alt = esc(badge_alt_text(badge))
    doc = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{target}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="BlogHub">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:url" content="{share}">
<meta property="og:image" content="{image}">
<meta property="og:image:secure_url" content="{image}">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="{w}">
<meta property="og:image:height" content="{h}">
<meta property="og:image:alt" content="{alt}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{description}">
<meta name="twitter:image" content="{image}">
<meta name="twitter:image:alt" content="{alt}">
<meta http-equiv="refresh" content="0; url={target}">
<style>body{{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;display:flex;min-height:100vh;
align-items:center;justify-content:center;margin:0;background:#fff1f2;color:#111827}}a{{color:#dc1f33}}</style>
</head><body><p>Redirecting to <a href="{target}">the badge on BlogHub</a>…</p></body></html>"""
    return HTMLResponse(doc, headers={"Cache-Control": "public, max-age=86400"})


_COPY_FORMATS = {"iframe": "iframe", "html": "HTML", "markdown": "Markdown"}


@router.get("/badges/{badge_id}/copy", response_class=HTMLResponse)
async def badge_copy_page(
    badge_id: uuid.UUID,
    format: str = Query(default="iframe", pattern="^(iframe|html|markdown)$"),
    db: AsyncSession = Depends(get_db),
):
    """Copy-only page for the embed codes — what the award email's embed buttons open.
    All three codes are in the page, so switching tabs is instant (no reload). Nothing
    is copied until the Copy button is pressed."""
    badge = await _load(db, badge_id)
    snippets = embed_snippets(badge, badge.publication)
    codes = {k: getattr(snippets, k) for k in _COPY_FORMATS}
    esc = lambda v: html.escape(v, quote=True)  # noqa: E731
    png = esc(badge_png_url(badge.id))
    alt = esc(badge_alt_text(badge))
    w, h = badge_dimensions(badge)
    tabs = "".join(
        f'<button type="button" class="tab{" on" if k == format else ""}" data-k="{k}">{v}</button>'
        for k, v in _COPY_FORMATS.items()
    )
    # JSON inside <script>: escape "<" so a code containing "</script>" can't break out.
    data = json.dumps({"codes": codes, "labels": _COPY_FORMATS}).replace("<", "\\u003c")
    doc = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>Copy embed code · BlogHub</title>
<style>
  *{{box-sizing:border-box}}
  body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px;
       background:#f6f7f9;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#111827}}
  .card{{width:100%;max-width:560px;background:#fff;border:1px solid #e5e7eb;border-radius:16px;padding:24px;
        box-shadow:0 10px 30px rgba(0,0,0,.06)}}
  .badge{{display:block;margin:0 auto 20px;max-width:100%;height:120px;width:auto}}
  .tabs{{display:flex;gap:6px;margin:0 0 12px}}
  .tab{{padding:6px 12px;border-radius:999px;border:1px solid #e5e7eb;background:#fff;color:#4b5563;font-size:13px;
       font-weight:600;cursor:pointer;font-family:inherit}}
  .tab.on{{background:#111827;border-color:#111827;color:#fff}}
  textarea{{width:100%;height:120px;resize:none;border:1px solid #e5e7eb;border-radius:10px;background:#f9fafb;
           padding:12px;font:12px/1.5 SFMono-Regular,Menlo,Consolas,monospace;color:#111827}}
  #copy{{margin-top:12px;width:100%;padding:14px;border:0;border-radius:10px;background:#dc2626;color:#fff;
        font-size:16px;font-weight:700;cursor:pointer;font-family:inherit}}
  #copy.done{{background:#16a34a}}
</style>
</head><body>
<div class="card">
  <img class="badge" src="{png}" alt="{alt}" width="{w}" height="{h}">
  <div class="tabs">{tabs}</div>
  <textarea id="code" readonly>{html.escape(codes[format])}</textarea>
  <button id="copy" type="button">Copy {_COPY_FORMATS[format]} code</button>
</div>
<script>
  const D = {data};
  let key = "{format}";
  const box = document.getElementById("code"), btn = document.getElementById("copy");
  const tabs = document.querySelectorAll(".tab");
  let timer;
  function show(k) {{
    key = k;
    box.value = D.codes[k];
    tabs.forEach((t) => t.classList.toggle("on", t.dataset.k === k));
    clearTimeout(timer); btn.classList.remove("done");
    btn.textContent = "Copy " + D.labels[k] + " code";
    history.replaceState(null, "", "?format=" + k);
  }}
  tabs.forEach((t) => t.addEventListener("click", () => show(t.dataset.k)));
  btn.addEventListener("click", async () => {{
    let ok = false;
    try {{ await navigator.clipboard.writeText(box.value); ok = true; }}
    catch (e) {{ box.focus(); box.select(); try {{ ok = document.execCommand("copy"); }} catch (e2) {{}} }}
    if (!ok) return;
    btn.textContent = "Copied ✓"; btn.classList.add("done");
    clearTimeout(timer);
    timer = setTimeout(() => {{ btn.textContent = "Copy " + D.labels[key] + " code"; btn.classList.remove("done"); }}, 2500);
  }});
</script>
</body></html>"""
    # Embed codes for a badge never change, so let the browser keep the page briefly.
    return HTMLResponse(doc, headers={"Cache-Control": "public, max-age=3600", "X-Robots-Tag": "noindex"})


@router.get("/badges/{badge_id}/embed", response_class=HTMLResponse)
async def badge_embed(
    badge_id: uuid.UUID,
    theme: str = _THEME,
    size: str = _SIZE,
    db: AsyncSession = Depends(get_db),
):
    """Tiny iframe document: a linked badge image. No JS, no cookies, transparent."""
    badge = await _load(db, badge_id)
    w, h = badge_dimensions(badge, size)
    alt = html.escape(badge_alt_text(badge), quote=True)
    link = html.escape(badge_link_url(badge, badge.publication), quote=True)
    png = html.escape(badge_png_url(badge.id, theme if theme in THEMES else "light", size=size), quote=True)
    oembed = html.escape(oembed_discovery_url(badge.id), quote=True)
    doc = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{alt}</title>
<meta name="robots" content="noindex">
<meta property="og:title" content="{alt}"><meta property="og:image" content="{png}">
<link rel="alternate" type="application/json+oembed" href="{oembed}" title="{alt}">
<style>html,body{{margin:0;padding:0;background:transparent;overflow:hidden}}
a,img{{display:block;border:0}}img{{width:{w}px;height:{h}px;max-width:100%;height:auto}}</style>
</head><body><a href="{link}" target="_blank" rel="noopener"><img src="{png}" alt="{alt}" width="{w}" height="{h}"></a></body></html>"""
    return HTMLResponse(doc, headers={
        "Cache-Control": "public, max-age=86400",
        "Content-Security-Policy": "frame-ancestors *",
    })


_BADGE_URL_RE = re.compile(r"/badges/([0-9a-fA-F-]{36})(?:[/.?#]|$)")


@router.get("/oembed")
async def oembed(
    url: str,
    format: str = "json",
    maxwidth: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    """oEmbed provider for badge URLs (badge page or embed page) — lets Ghost and other
    oEmbed-aware editors turn a pasted badge link into an embedded badge."""
    if format != "json":
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Only JSON is supported")
    allowed = (settings.FRONTEND_URL.rstrip("/"), settings.BACKEND_URL.rstrip("/"))
    match = _BADGE_URL_RE.search(url)
    if not match or not url.startswith(allowed):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not a BlogHub badge URL")
    try:
        badge_id = uuid.UUID(match.group(1))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not a BlogHub badge URL")
    badge = await _load(db, badge_id)
    return Response(
        content=json.dumps(oembed_payload(badge, maxwidth)),
        media_type="application/json",
        headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=86400"},
    )


# ── JSON ──────────────────────────────────────────────────────────────────────


MAX_LOOKUP_IDS = 60


@router.get("/badges/for-publications", response_model=dict[str, BadgeOut])
async def badges_for_publications(
    ids: str = Query(..., max_length=60 * 37, description="Comma-separated publication ids"),
    db: AsyncSession = Depends(get_db),
):
    """Best badge per publication, for list rows: {publication_id: badge}."""
    raw = [part.strip() for part in ids.split(",") if part.strip()]
    if len(raw) > MAX_LOOKUP_IDS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"At most {MAX_LOOKUP_IDS} ids")
    pub_ids = []
    for part in raw:
        try:
            pub_ids.append(uuid.UUID(part))
        except ValueError:
            continue
    return await best_badges_for(db, pub_ids)


@router.get("/badges/current", response_model=CurrentBadgesOut)
async def current_badges(
    category: str | None = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
):
    """Latest Top Blog of the Day plus the latest month's top 3 (one category or all)."""
    if category and category != CUSTOM_CATEGORY:
        try:
            category = normalize_category(category)
        except ValueError:
            category = None
    return await get_current_badges(db, category or None)


def _require_cron(secret: str | None) -> None:
    if not settings.CRON_SECRET or secret != settings.CRON_SECRET:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing cron secret")


_CRON = Header(default=None, alias="X-Cron-Secret")


@router.post("/badges/award", response_model=AwardBadgesOut)
async def award_badges(x_cron_secret: str | None = _CRON, db: AsyncSession = Depends(get_db)):
    """Run every award job (featured, day, month) and send all owed emails.
    The hourly scheduler does exactly this."""
    _require_cron(x_cron_secret)
    return await award_all(db)


async def _award_response(db: AsyncSession, ids: list[uuid.UUID], send_email: bool) -> dict:
    emails = await send_due_badge_emails(db, ids) if send_email else 0
    return {"awarded": len(ids), "emails_sent": emails, "badges": await describe_badges(db, ids)}


@router.post("/badges/award/featured")
async def award_featured(
    send_email: bool = True,
    x_cron_secret: str | None = _CRON,
    db: AsyncSession = Depends(get_db),
):
    """Featured badges for paid + approved runs whose start date has arrived."""
    _require_cron(x_cron_secret)
    return await _award_response(db, await award_featured_badges(db), send_email)


@router.post("/badges/award/day")
async def award_day(
    day: date | None = Query(default=None, description="UTC day, YYYY-MM-DD. Default: last 7 finished days."),
    send_email: bool = True,
    x_cron_secret: str | None = _CRON,
    db: AsyncSession = Depends(get_db),
):
    """Top Blog of the Day (top submission of a finished UTC day)."""
    _require_cron(x_cron_secret)
    try:
        ids = await award_daily_badges(db, day)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return await _award_response(db, ids, send_email)


@router.post("/badges/award/month")
async def award_month(
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$", description="YYYY-MM. Default: last month."),
    send_email: bool = True,
    x_cron_secret: str | None = _CRON,
    db: AsyncSession = Depends(get_db),
):
    """Top 3 publications per category for a finished month."""
    _require_cron(x_cron_secret)
    month_start = None
    if month:
        y, m = (int(x) for x in month.split("-"))
        if not 1 <= m <= 12:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid month")
        month_start = date(y, m, 1)
    try:
        ids = await award_monthly_badges(db, month_start)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return await _award_response(db, ids, send_email)


@router.post("/badges/send-emails")
async def send_badge_emails(x_cron_secret: str | None = _CRON, db: AsyncSession = Depends(get_db)):
    """Send every badge email that hasn't gone out yet."""
    _require_cron(x_cron_secret)
    return {"emails_sent": await send_due_badge_emails(db)}


@router.post("/badges/{badge_id}/send-email")
async def resend_badge_email(
    badge_id: uuid.UUID,
    to: str | None = Query(default=None, max_length=256, description="Send to this address instead of the owner."),
    x_cron_secret: str | None = _CRON,
    db: AsyncSession = Depends(get_db),
):
    """(Re)send one badge's award email — even if it was already sent. For testing."""
    _require_cron(x_cron_secret)
    if not settings.RESEND_API_KEY:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="RESEND_API_KEY is not set")
    badge = await _load(db, badge_id)
    recipient = to or (badge.user.email if badge.user else None)
    ok = await send_badge_email(db, badge, to_email=to)
    await db.commit()
    if not ok:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Email was not sent (see server logs)")
    return {"sent_to": recipient, "badge": (await describe_badges(db, [badge.id]))[0]}


@router.get("/users/me/badges", response_model=list[BadgeOut])
async def my_badges(db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    return await list_user_badges(db, current_user.id)


@router.get("/publications/{publication_id}/badges", response_model=list[BadgeOut])
async def publication_badges(publication_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await list_publication_badges(db, publication_id)


@router.get("/badges/{badge_id}", response_model=BadgeOut)
async def badge_detail(badge_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    badge = await _load(db, badge_id)
    return badge_to_out(badge, badge.publication, badge.user)
