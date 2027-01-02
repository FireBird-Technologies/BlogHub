import base64
import html
import logging
import re
from datetime import timezone
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import httpx

from app.settings import settings


logger = logging.getLogger(__name__)

RESEND_ENDPOINT = "https://api.resend.com/emails"

# UTM tag for links in the product-update emails. Mirrors the featured announcement's
# tag (same utm_source="bloghub", utm_medium="email") but its own utm_campaign="update"
# / utm_content="update_email", so clicks from an update email are distinguishable from
# the featured campaign and from on-site clicks in the site's analytics.
_UPDATE_EMAIL_UTM = {
    "utm_source": "bloghub",
    "utm_medium": "email",
    "utm_campaign": "update",
    "utm_content": "update_email",
}


def _with_update_email_utm(url: str) -> str:
    """Append the update-email UTM tag to an outbound URL.

    Preserves any query string already on the link and never overwrites a param already
    set. Falls back to the raw URL for anything that isn't a parseable absolute http(s)
    link, so a bad URL degrades to a plain link rather than breaking the send.
    """
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            return url
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        for key, value in _UPDATE_EMAIL_UTM.items():
            query.setdefault(key, value)
        return urlunsplit(parts._replace(query=urlencode(query)))
    except Exception:  # noqa: BLE001
        return url


def _publication_detail_url(pub) -> str:
    """Public BlogHub detail-page URL for a publication (slug + short id)."""
    slug = re.sub(r"[^a-z0-9]+", "-", (pub.title or "").lower()).strip("-")[:60].rstrip("-")
    short_id = str(pub.id).replace("-", "")[:8].lower()
    path = f"/publications/{slug}-{short_id}" if slug else f"/publications/{short_id}"
    return f"{settings.FRONTEND_URL}{path}"


def _format_feature_announcement_time(email) -> str | None:
    """Author-facing scheduled send time, in the timezone they chose."""
    send_at = getattr(email, "scheduled_at", None)
    if send_at is None:
        return None

    tz_name = (getattr(email, "author_timezone", None) or "UTC").strip() or "UTC"
    try:
        zone = ZoneInfo(tz_name)
    except Exception:  # noqa: BLE001
        tz_name = "UTC"
        zone = timezone.utc

    if send_at.tzinfo is None:
        send_at = send_at.replace(tzinfo=timezone.utc)
    local = send_at.astimezone(zone)
    label = f"{local.strftime('%b %d, %Y, %I:%M %p').replace(' 0', ' ')} ({tz_name})"
    return html.escape(label)


def _row(label: str, value: str) -> str:
    return (
        f'<tr><td style="padding:4px 12px 4px 0;color:#6b7280;'
        f'vertical-align:top;white-space:nowrap;">{html.escape(label)}</td>'
        f'<td style="padding:4px 0;color:#111827;">{value}</td></tr>'
    )


async def send_claim_notification(
    *,
    claim_id,
    publication,
    claimer_name: str,
    claimer_email: str,
    social_links: list[dict],
    original_url: str | None,
    comment: str | None = None,
    approve_url: str | None = None,
    block_url: str | None = None,
) -> None:
    """Best-effort email to the site owner when a publication is claimed.

    Never raises: if Resend is not configured or the request fails, we log a
    warning and return so the claim itself is still persisted.
    """
    if not settings.RESEND_API_KEY or not settings.CLAIM_NOTIFY_EMAIL:
        logger.warning(
            "Claim email skipped: RESEND_API_KEY or CLAIM_NOTIFY_EMAIL not configured."
        )
        return

    socials_html = "".join(
        f'<div><a href="{html.escape(str(s.get("url", "")))}" '
        f'style="color:#111827;">{html.escape(str(s.get("label", "Link")))}</a> '
        f'— {html.escape(str(s.get("url", "")))}</div>'
        for s in social_links
        if s.get("url")
    ) or '<span style="color:#9ca3af;">None provided</span>'

    original_html = (
        f'<a href="{html.escape(original_url)}" style="color:#111827;">{html.escape(original_url)}</a>'
        if original_url
        else '<span style="color:#9ca3af;">None provided</span>'
    )

    comment_html = (
        html.escape(comment).replace("\n", "<br>")
        if comment
        else '<span style="color:#9ca3af;">None provided</span>'
    )

    pub_title = html.escape(publication.title or "")
    pub_url = html.escape(publication.url or "")
    claim_id_str = html.escape(str(claim_id))

    # Two opposed actions, colour-coded: green approves and transfers ownership, red
    # blocks the claimer and deletes their publications. Each is rendered only when
    # its URL is supplied, and both land on a password-protected confirmation page.
    action_buttons = []
    if approve_url:
        safe_approve_url = html.escape(approve_url)
        action_buttons.append(
            f"""
        <a href="{safe_approve_url}"
           style="display:inline-block;background:#16a34a;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          Approve &amp; Transfer Ownership
        </a>"""
        )
    if block_url:
        safe_block_url = html.escape(block_url)
        action_buttons.append(
            f"""
        <a href="{safe_block_url}"
           style="display:inline-block;margin-top:10px;background:#dc2626;color:#ffffff;
                  font-size:14px;font-weight:600;text-decoration:none;padding:12px 28px;
                  border-radius:8px;">
          Block User &amp; Delete Publications
        </a>"""
        )

    approve_button_html = ""
    if action_buttons:
        approve_button_html = f"""
      <div style="margin-top:24px;text-align:center;">{"".join(action_buttons)}
        <p style="color:#9ca3af;font-size:11px;margin-top:10px;">
          Both buttons lead to a password-protected page to confirm the action.
        </p>
      </div>"""

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <h2 style="color:#111827;font-size:18px;margin:0 0 4px;">New publication claim</h2>
      <p style="color:#6b7280;font-size:13px;margin:0 0 16px;">
        Someone has claimed a publication on BlogHub. Review the details below and approve if it checks out.
      </p>
      <table style="font-size:14px;border-collapse:collapse;width:100%;">
        {_row("Publication", f'<a href="{pub_url}" style="color:#111827;">{pub_title}</a>')}
        {_row("BlogHub URL", f'<a href="{pub_url}" style="color:#111827;">{pub_url}</a>')}
        {_row("Claim ID", f'<code>{claim_id_str}</code>')}
        {_row("Claimer name", html.escape(claimer_name))}
        {_row("Claimer email", html.escape(claimer_email))}
        {_row("Original link", original_html)}
        {_row("Social profiles", socials_html)}
        {_row("Message", comment_html)}
      </table>
      {approve_button_html}
    </div>
    """

    payload = {
        "from": settings.CLAIM_FROM_EMAIL,
        "to": [settings.CLAIM_NOTIFY_EMAIL],
        "reply_to": claimer_email,
        "subject": f"BlogHub claim: {publication.title}",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend claim email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend claim email error: %s", exc)


async def send_claim_approved_notification(
    *,
    to_email: str,
    publication,
    claimer_name: str | None = None,
) -> None:
    """Best-effort email to the new owner when their claim is approved.

    Goes to the claimer (not the site owner), so it only requires RESEND_API_KEY.
    Never raises: logs a warning on misconfiguration/failure and returns.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Claim-approved email skipped: RESEND_API_KEY not configured.")
        return
    if not to_email:
        logger.warning("Claim-approved email skipped: no recipient email.")
        return

    detail_url = _publication_detail_url(publication)
    safe_detail_url = html.escape(detail_url)
    pub_title = html.escape(publication.title or "your publication")
    greeting = f"Hi {html.escape(claimer_name)}," if claimer_name and claimer_name.strip() else "Hi,"

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 8px;">{greeting}</p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Good news — your claim for <strong>{pub_title}</strong> on BlogHub has been approved. You now have full access to manage and update your publication listing.
      </p>
      <div style="margin-top:24px;text-align:center;">
        <a href="{safe_detail_url}"
           style="display:inline-block;background:#dc2626;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          Check it out
        </a>
      </div>
    </div>
    """

    payload = {
        "from": settings.CLAIM_FROM_EMAIL,
        "to": [to_email],
        "subject": "Your BlogHub claim was approved",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend claim-approved email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend claim-approved email error: %s", exc)


async def send_feature_purchase_notification(
    *,
    slot,
    publication,
    buyer_name: str | None,
    buyer_email: str | None,
) -> None:
    """Best-effort review request to the site owner when a featured slot is paid for.

    Goes to the owner ONLY — no CC to the buyer, because it carries the approve and
    reject buttons. The buyer is told separately (see
    `send_feature_pending_review_notification`).

    Never raises — the payment is already recorded by the time we get here, and a
    Resend outage must not make the Stripe webhook fail.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Feature purchase email skipped: RESEND_API_KEY not configured.")
        return

    detail_url = _publication_detail_url(publication)
    pub_title = html.escape(publication.title or "")
    amount = f"${slot.amount_cents / 100:,.2f} {slot.currency.upper()}"
    dates = f"{slot.start_date.isoformat()} → {slot.end_date.isoformat()}"
    review_url = html.escape(f"{settings.FRONTEND_URL}/admin/approve-featured?slot_id={slot.id}")

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <h2 style="color:#111827;font-size:18px;margin:0 0 4px;">Featured slot purchased — needs review</h2>
      <p style="color:#6b7280;font-size:13px;margin:0 0 16px;">
        This booking is <strong>paid but not live</strong>. It will only appear on the site
        once you approve it. Rejecting it releases the dates so someone else can book them
        (refund the payment in the Stripe dashboard).
      </p>
      <table style="font-size:14px;border-collapse:collapse;width:100%;">
        {_row("Publication", f'<a href="{html.escape(detail_url)}" style="color:#111827;">{pub_title}</a>')}
        {_row("Link", f'<a href="{html.escape(publication.url or "")}" style="color:#111827;">{html.escape(publication.url or "—")}</a>')}
        {_row("Buyer", html.escape(buyer_name or "—"))}
        {_row("Buyer email", html.escape(buyer_email or "—"))}
        {_row("Featured dates", html.escape(dates))}
        {_row("Duration", f"{slot.duration_days} days")}
        {_row("Amount paid", html.escape(amount))}
        {_row("Stripe session", f'<code>{html.escape(str(slot.stripe_session_id or "—"))}</code>')}
      </table>
      <div style="margin-top:24px;text-align:center;">
        <a href="{review_url}"
           style="display:inline-block;background:#dc2626;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          Review this booking
        </a>
        <p style="color:#9ca3af;font-size:11px;margin-top:10px;">
          Opens a password-protected page where you can approve or reject it.
        </p>
      </div>
    </div>
    """

    payload = {
        "from": settings.FEATURE_FROM_EMAIL,
        "to": [settings.FEATURE_NOTIFY_EMAIL],
        "subject": f"BlogHub feature needs review: {publication.title}",
        "html": body,
    }
    if buyer_email:
        payload["reply_to"] = buyer_email

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend feature purchase email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend feature purchase email error: %s", exc)


async def send_feature_pending_review_notification(
    *,
    to_email: str | None,
    buyer_name: str | None,
    publication,
    slot,
    announcement_email=None,
) -> None:
    """Receipt to the buyer: we have their money, and their booking is under review.

    Split out from the owner's email because that one carries the approve/reject
    buttons. Never raises.
    """
    if not settings.RESEND_API_KEY or not to_email:
        return

    pub_title = html.escape(publication.title or "your publication")
    dates = html.escape(f"{slot.start_date.isoformat()} → {slot.end_date.isoformat()}")
    greeting = f"Hi {html.escape(buyer_name)}," if buyer_name and buyer_name.strip() else "Hi,"
    send_time = _format_feature_announcement_time(announcement_email)
    send_time_html = (
        f"""
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Your announcement email is set to send at <strong>{send_time}</strong>, after our team
        approves the booking.
      </p>"""
        if send_time
        else ""
    )

    profile_url = html.escape(f"{settings.FRONTEND_URL}/profile")

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 8px;">{greeting}</p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Thanks — we&#39;ve received your payment to feature <strong>{pub_title}</strong> on BlogHub
        for <strong>{dates}</strong>.
      </p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        We&#39;ve saved the announcement email you wrote for BlogHub subscribers. Nothing is sent
        until our team approves the booking.
      </p>
      {send_time_html}
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Our team then approves the booking, and your publication goes live at the top of the home
        page and dashboard on your start date. We&#39;ll email you when it&#39;s approved.
      </p>
      <div style="margin-top:24px;text-align:center;">
        <a href="{profile_url}"
           style="display:inline-block;background:#dc2626;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          View your booking
        </a>
      </div>
      <p style="color:#9ca3af;font-size:12px;line-height:1.6;margin:20px 0 0;">
        If anything looks wrong, contact us at
        <a href="mailto:{html.escape(settings.FEATURE_NOTIFY_EMAIL)}" style="color:#9ca3af;">{html.escape(settings.FEATURE_NOTIFY_EMAIL)}</a>.
      </p>
    </div>
    """

    payload = {
        "from": settings.FEATURE_FROM_EMAIL,
        "to": [to_email],
        "reply_to": settings.FEATURE_NOTIFY_EMAIL,
        "subject": "Your BlogHub feature is booked",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend pending-review email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend pending-review email error: %s", exc)


async def send_feature_approved_notification(
    *,
    to_email: str | None,
    author_name: str | None,
    publication,
    slot,
    announcement_pending: bool,
    announcement_email=None,
) -> None:
    """Tell the author their booking has been approved by our team."""
    if not settings.RESEND_API_KEY or not to_email:
        return

    pub_title = html.escape(publication.title or "your publication")
    profile_url = html.escape(f"{settings.FRONTEND_URL}/profile")
    greeting = f"Hi {html.escape(author_name)}," if author_name and author_name.strip() else "Hi,"
    start = html.escape(slot.start_date.isoformat())
    send_time = _format_feature_announcement_time(announcement_email)

    # Only nag them about the announcement if they still have to approve it.
    announcement_html = (
        f"""
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        One thing still needs you: the announcement email we drafted for your publication is
        waiting for you to finalise it. Until you do, it won&#39;t be sent to subscribers.
      </p>
      <div style="margin-top:24px;text-align:center;">
        <a href="{profile_url}"
           style="display:inline-block;background:#dc2626;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          Finalise your announcement
        </a>
      </div>"""
        if announcement_pending
        else f"""
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Your announcement email is approved and scheduled — it goes out to BlogHub subscribers at
        <strong>{send_time}</strong>. Nothing more for you to do.
      </p>"""
        if send_time
        else f"""
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Your announcement email is approved and scheduled — it goes out to BlogHub subscribers
        at the scheduled time. Nothing more for you to do.
      </p>"""
    )

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 8px;">{greeting}</p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Good news — your featured booking for <strong>{pub_title}</strong> has been approved. It
        goes live at the top of the BlogHub home page and dashboard on <strong>{start}</strong>.
      </p>
      {announcement_html}
    </div>
    """

    payload = {
        "from": settings.FEATURE_FROM_EMAIL,
        "to": [to_email],
        "reply_to": settings.FEATURE_NOTIFY_EMAIL,
        "subject": f"Your BlogHub feature is approved: {publication.title}",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend draft-ready email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend draft-ready email error: %s", exc)


async def send_feature_rejected_notification(
    *,
    to_email: str | None,
    author_name: str | None,
    publication,
    slot,
) -> None:
    """Tell the buyer their paid booking was cancelled by our team, and that a refund
    is on its way. The refund itself is issued by hand in the Stripe dashboard."""
    if not settings.RESEND_API_KEY or not to_email:
        return

    pub_title = html.escape(publication.title or "your publication")
    greeting = f"Hi {html.escape(author_name)}," if author_name and author_name.strip() else "Hi,"
    dates = html.escape(f"{slot.start_date.isoformat()} → {slot.end_date.isoformat()}")
    contact_email = html.escape(settings.FEATURE_NOTIFY_EMAIL)

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 8px;">{greeting}</p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        We&#39;re sorry to let you know that your featured booking for <strong>{pub_title}</strong>
        ({dates}) has been cancelled by our review team, so it won&#39;t run.
      </p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        You will be refunded your paid amount. Refunds are issued back to your original payment method
        and usually arrive within <strong>3–4 business days</strong>, and always within
        <strong>10 days</strong> at the latest.
      </p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        If you have any questions or the refund doesn&#39;t arrive in that time, just reach out to us at
        <a href="mailto:{contact_email}" style="color:#dc2626;text-decoration:none;">{contact_email}</a>
        and we&#39;ll help sort it out.
      </p>
    </div>
    """

    payload = {
        "from": settings.FEATURE_FROM_EMAIL,
        "to": [to_email],
        "reply_to": settings.FEATURE_NOTIFY_EMAIL,
        "subject": f"Your BlogHub feature booking was cancelled: {publication.title}",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend feature-rejected email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend feature-rejected email error: %s", exc)


async def send_feature_expiring_notification(
    *,
    to_email: str | None,
    author_name: str | None,
    publication,
    slot,
    renew_url: str,
) -> None:
    """Tell the author, on the morning of the last day, that their run ends today.

    Leads with what the placement actually earned them — those two numbers are the
    honest argument for booking again, and they are the one thing the author can't
    look up once the run is over and the card is gone.

    Sent from the update-email address rather than the featured one, so replies land
    with the team that handles product mail.
    """
    if not settings.RESEND_API_KEY or not to_email:
        return

    pub_title = html.escape(publication.title or "your publication")
    greeting = f"Hi {html.escape(author_name)}," if author_name and author_name.strip() else "Hi,"
    dates = html.escape(f"{slot.start_date.isoformat()} → {slot.end_date.isoformat()}")
    safe_renew_url = html.escape(renew_url)

    stats_html = _row("Run dates", dates) + _row("Readers reached", f"{slot.impression_count:,}") + _row(
        "Clicks to your publication", f"{slot.click_count:,}"
    )

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 8px;">{greeting}</p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Your featured run for <strong>{pub_title}</strong> ends <strong>today</strong>. After
        tonight it comes off the top of the BlogHub home page and dashboard.
      </p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 8px;">
        Here&#39;s what the slot did for you so far:
      </p>
      <table style="font-size:14px;border-collapse:collapse;margin:0 0 20px;">
        {stats_html}
      </table>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Want to keep going? Extend your feature slot by booking another one now. You can
        reserve the earliest available slot, and schedule another announcement email as well.
      </p>
      <div style="margin-top:24px;text-align:center;">
        <a href="{safe_renew_url}"
           style="display:inline-block;background:#dc2626;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          Extend your feature
        </a>
      </div>
    </div>
    """

    payload = {
        "from": settings.FEATURE_FROM_EMAIL,
        "to": [to_email],
        "reply_to": settings.UPDATE_EMAIL_REPLY_TO,
        "subject": f"Your BlogHub feature ends today: {publication.title}",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend feature-expiring email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend feature-expiring email error: %s", exc)


async def _post_resend(payload: dict, label: str) -> bool:
    """POST one email to Resend. Returns True on success; never raises."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend %s email failed (%s): %s", label, resp.status_code, resp.text)
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend %s email error: %s", label, exc)
        return False


async def send_feature_benefits_email(
    *,
    to_email: str | None,
    author_name: str | None,
    unsubscribe_token: str,
) -> bool:
    """The follow-up to someone who opened "Feature your publication" and didn't book.

    Says what a featured run gets them, with the same estimates the site shows (marked
    as estimates), and links back to the booking. No backlink or SEO-link claims.
    Returns True if Resend accepted it.
    """
    if not settings.RESEND_API_KEY or not to_email:
        return False

    greeting = f"Hi {html.escape(author_name)}," if author_name and author_name.strip() else "Hi,"
    book_url = html.escape(f"{settings.FRONTEND_URL}/dashboard")
    faq_url = html.escape(f"{settings.FRONTEND_URL}/featured-faq")
    previous_url = html.escape(f"{settings.FRONTEND_URL}/featured/previous")
    unsubscribe_url = html.escape(
        f"{settings.BACKEND_URL}/api/users/unsubscribe-digest?token={unsubscribe_token}"
    )
    li = 'style="margin:0 0 8px;"'

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 8px;">{greeting}</p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        You were looking at featuring your publication on BlogHub earlier. In case it helps
        you decide, here is what a featured run gets you:
      </p>
      <ul style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;padding-left:20px;">
        <li {li}><strong>The top spot</strong> on the BlogHub home page and dashboard, where
          around 15,000 visitors land each month.</li>
        <li {li}><strong>An announcement email to every BlogHub user</strong> (about 3,000
          sends), written by you, with your own button and link.</li>
        <li {li}><strong>A Featured Publication badge</strong> you can embed on your site and
          share.</li>
        <li {li}><strong>A permanent place on
          <a href="{previous_url}" style="color:#dc2626;">Previous Featured</a></strong>, so
          readers can still find you after the run ends.</li>
        <li {li}><strong>Your numbers</strong>: we track the readers who saw your card and the
          clicks it sent you, and send you the results.</li>
      </ul>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Based on past features, a run has brought around 300 clicks, 20 new customers or 50 new
        subscribers. These are estimates from earlier runs, not a guarantee for yours.
        <a href="{previous_url}" style="color:#dc2626;">See who has been featured before</a>.
      </p>
      <div style="margin-top:24px;text-align:center;">
        <a href="{book_url}"
           style="display:inline-block;background:#dc2626;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          Pick your dates
        </a>
        <p style="color:#6b7280;font-size:12px;margin-top:12px;">
          Questions first? Read the <a href="{faq_url}" style="color:#6b7280;">featured FAQ</a>
          or just reply to this email.
        </p>
      </div>
      <p style="color:#9ca3af;font-size:11px;margin-top:32px;text-align:center;">
        <a href="{unsubscribe_url}" style="color:#9ca3af;text-decoration:underline;">Unsubscribe</a>
      </p>
    </div>
    """

    return await _post_resend(
        {
            "from": settings.FEATURE_FROM_EMAIL,
            "to": [to_email],
            "reply_to": settings.UPDATE_EMAIL_REPLY_TO,
            "subject": "What featuring your publication on BlogHub gets you",
            "html": body,
        },
        "feature-benefits",
    )


async def send_abandoned_feature_digest(entries: list[dict]) -> bool:
    """Tell the admin who opened "Feature your publication" and didn't complete it.

    `entries`: dicts with name, email, opened_at, checkout_started, nudge_sent.
    Returns True if Resend accepted it.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Abandoned-feature digest skipped: RESEND_API_KEY not configured.")
        return False

    cell = 'style="padding:6px 10px;border-bottom:1px solid #e5e7eb;text-align:left;"'
    rows_html = "".join(
        f"<tr>"
        f"<td {cell}>{html.escape(e.get('name') or '-')}</td>"
        f"<td {cell}><a href=\"mailto:{html.escape(e.get('email') or '')}\" style=\"color:#111827;\">"
        f"{html.escape(e.get('email') or '-')}</a></td>"
        f"<td {cell}>{html.escape(e['opened_at'].strftime('%Y-%m-%d %H:%M UTC'))}</td>"
        f"<td {cell}>{'Stripe checkout' if e.get('checkout_started') else 'Opened the modal'}</td>"
        f"<td {cell}>{'Yes' if e.get('nudge_sent') else 'No (unsubscribed or deleted)'}</td>"
        f"</tr>"
        for e in entries
    )
    plain_list = ", ".join(html.escape(e["email"]) for e in entries if e.get("email"))

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:720px;margin:0 auto;">
      <h2 style="color:#111827;font-size:18px;margin:0 0 4px;">
        {len(entries)} {'person' if len(entries) == 1 else 'people'} didn&#39;t finish featuring
      </h2>
      <p style="color:#6b7280;font-size:13px;margin:0 0 16px;">
        They opened "Feature your publication" and had not paid 4 hours later. Each was sent
        the benefits email unless noted.
      </p>
      <table style="font-size:13px;border-collapse:collapse;width:100%;">
        <tr>
          <th {cell}>Name</th><th {cell}>Email</th><th {cell}>Opened</th>
          <th {cell}>Got as far as</th><th {cell}>Benefits email sent</th>
        </tr>
        {rows_html}
      </table>
      <p style="color:#6b7280;font-size:12px;margin-top:16px;">All emails: {plain_list}</p>
    </div>
    """

    return await _post_resend(
        {
            "from": settings.FEATURE_FROM_EMAIL,
            "to": [settings.FEATURE_NOTIFY_EMAIL],
            "subject": f"BlogHub: {len(entries)} didn't complete featuring",
            "html": body,
        },
        "abandoned-feature-digest",
    )


ICON_SHARE_KEYS = {"x", "linkedin"}


def _unicode_bold(text: str) -> str:
    """Email subjects are plain text, so "bold" means Unicode Mathematical Sans-Serif
    Bold letters/digits (rendered bold by Gmail, Apple Mail, Outlook). Other characters
    (spaces, punctuation, non-Latin) pass through unchanged."""
    out = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr(0x1D5D4 + ord(ch) - ord("A")))
        elif "a" <= ch <= "z":
            out.append(chr(0x1D5EE + ord(ch) - ord("a")))
        elif "0" <= ch <= "9":
            out.append(chr(0x1D7EC + ord(ch) - ord("0")))
        else:
            out.append(ch)
    return "".join(out)


async def send_badge_awarded_notification(
    *,
    to_email: str | None,
    author_name: str | None,
    publication,
    badge,
    badge_info,
) -> bool:
    """Tell the owner their publication earned a badge.

    Short and congratulatory: a "Congratulations!" heading, two sentences, the badge, a one-line publication card, then three
    compact rows — To download (badge / landscape / square), Share (network icons) and
    Embed (iframe / HTML / Markdown). Email can't copy to the clipboard, so each embed
    link opens a tiny copy-only page (`/api/badges/{id}/copy`) that copies the code. The badge
    and icons are inline (CID) attachments. Returns True when Resend accepted it, so
    failed sends are retried next tick.
    """
    if not settings.RESEND_API_KEY or not to_email:
        return False

    pub_title = publication.title or "your publication"
    t = html.escape(pub_title)
    greeting = f"Hi {html.escape(author_name)}," if author_name and author_name.strip() else "Hi,"
    ps, pe = badge.period_start, badge.period_end

    if badge.type == "day":
        when = f"{ps.strftime('%b')} {ps.day}, {ps.year}"
        subject = f"Congratulations! {pub_title} is BlogHub's “{_unicode_bold('Top Blog of the Day')}”"
        lead = (
            f"<strong>{t}</strong> just won BlogHub&#39;s <strong>Top Blog of the Day</strong> "
            f"badge ({html.escape(when)}). Readers loved it more than anything else on BlogHub that day."
        )
    elif badge.type == "month":
        from app.helpers.badge_render import award_label

        # Same wording as the badge itself: "Top in Tech for Sep 2026" (1st, 2nd and 3rd).
        award = award_label(badge, badge.category or publication.category)
        subject = f"Congratulations! {pub_title} is “{_unicode_bold(award)}” on BlogHub"
        lead = (
            f"<strong>{t}</strong> just won BlogHub&#39;s <strong>{html.escape(award)}</strong> badge. "
            f"That puts it among the very best in its category this month."
        )
    else:
        run = f"{ps.strftime('%b')} {ps.day} – {pe.strftime('%b')} {pe.day}, {pe.year}"
        subject = f"Congratulations! {pub_title} is now a “{_unicode_bold('Featured Publication')}” on BlogHub"
        lead = (
            f"<strong>{t}</strong> just earned BlogHub&#39;s <strong>Featured Publication</strong> "
            f"badge ({html.escape(run)}). It&#39;s now in the spotlight for every reader on BlogHub."
        )

    page = badge_info.page_url
    detail_link = html.escape(badge_info.link_url)
    alt = html.escape(badge_info.alt)
    w, h = badge_info.width, badge_info.height
    # The badge travels inside the email as an inline (CID) attachment, so it shows even
    # where the image URL isn't publicly reachable (local dev) or remote images are
    # blocked. Falls back to the hosted PNG if rendering fails.
    inline_badge = None
    try:
        from app.helpers.badge_render import render_badge_png

        inline_badge = base64.b64encode(render_badge_png(badge, "light")).decode()
        png = "cid:bloghub-badge"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Badge email: inline render failed, using hosted image: %s", exc)
        png = html.escape(badge_info.png_url)

    thumb = (
        f'<td width="56" style="padding:0 12px 0 0;vertical-align:middle;">'
        f'<img src="{html.escape(publication.image_url)}" alt="" width="56" height="56" '
        f'style="display:block;width:56px;height:56px;border-radius:10px;object-fit:cover;border:1px solid #f3f4f6;" /></td>'
        if publication.image_url
        else ""
    )
    meta = html.escape(
        f"{publication.category} · {badge.upvote_count:,} upvote{'s' if badge.upvote_count != 1 else ''}"
        f" · {badge.comment_count:,} comment{'s' if badge.comment_count != 1 else ''}"
    )

    from app.helpers.badges import badge_copy_url, badge_share_targets

    icons_used: list[str] = []

    def _icon(name: str, size: int, label: str = "") -> str:
        if name not in icons_used:
            icons_used.append(name)
        return (
            f'<img src="cid:icon-{name}" alt="{html.escape(label)}" width="{size}" height="{size}" '
            f'style="display:inline-block;border:0;width:{size}px;height:{size}px;vertical-align:middle;" />'
        )

    def _label(text: str) -> str:
        return (
            f'<p style="margin:0 0 8px;color:#9ca3af;font-size:11px;font-weight:700;'
            f'letter-spacing:0.08em;text-transform:uppercase;">{text}</p>'
        )

    def _chip(icon: str, text: str, href: str, trailing: str = "") -> str:
        return (
            f'<td style="padding:0 6px 6px 0;">'
            f'<a href="{html.escape(href)}" style="display:inline-block;white-space:nowrap;border:1px solid #e5e7eb;'
            f'border-radius:8px;padding:6px 10px;color:#374151;font-size:13px;font-weight:500;text-decoration:none;">'
            f"{_icon(icon, 16, text)}&nbsp;&nbsp;{html.escape(text)}{trailing}</a></td>"
        )

    download_mark = f"&nbsp;&nbsp;{_icon('download', 14, 'download')}"
    downloads = "".join(
        [
            _chip("image", "Badge", badge_info.download_url, download_mark),
            _chip("landscape", "Landscape image", badge_info.social_download_url, download_mark),
            _chip("square", "Square image", badge_info.social_square_download_url, download_mark),
        ]
    )
    # Share on X and LinkedIn only.
    share_items = badge_share_targets(badge, publication, badge_info.share_url)
    shares = "".join(
        f'<td style="padding:0 12px 6px 0;"><a href="{html.escape(href)}" title="{html.escape(name)}" '
        f'style="text-decoration:none;">{_icon(key, 24, name.split(" (")[0])}</a></td>'
        for key, name, href in share_items
    )
    embeds = "".join(
        _chip("code", label, badge_copy_url(badge.id, key), f"&nbsp;&nbsp;{_icon('copy', 14, 'copy')}")
        for key, label in (("iframe", "iframe"), ("html", "HTML"), ("markdown", "Markdown"))
    )

    def _section_row(cells: str) -> str:
        return (
            f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 0 16px;">'
            f"<tr>{cells}</tr></table>"
        )

    sections = (
        _label("To download") + _section_row(downloads)
        + _label("Share") + _section_row(shares)
        + _label("Embed on your site") + _section_row(embeds)
    )

    # The badge's own medal (gold/silver/bronze/featured) instead of a generic emoji.
    inline_medal = None
    try:
        from app.helpers.badge_render import medal_size, render_medal_png

        inline_medal = base64.b64encode(render_medal_png(badge, 24)).decode()
        mw, mh = medal_size(24)
        medal_html = (
            f'<img src="cid:bloghub-medal" alt="" width="{mw}" height="{mh}" '
            f'style="display:inline-block;border:0;width:{mw}px;height:{mh}px;vertical-align:-6px;margin-right:6px;" />'
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Badge email: medal render failed: %s", exc)
        medal_html = ""

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:520px;margin:0 auto;color:#374151;">
      <p style="font-size:14px;line-height:1.6;margin:0 0 6px;">{greeting}</p>
      <p style="font-size:24px;line-height:1.3;font-weight:800;color:#111827;margin:0 0 10px;">
        {medal_html}Congratulations!</p>
      <p style="font-size:15px;line-height:1.6;margin:0 0 8px;">{lead}</p>
      <p style="font-size:15px;line-height:1.6;margin:0 0 22px;">
        This is a real win, and you earned it. Show it off: download your badge, share it
        with your readers or put it on your site.</p>

      <div style="text-align:center;margin:0 0 22px;">
        <a href="{html.escape(page)}"><img src="{png}" alt="{alt}" width="{w}" height="{h}"
           style="display:inline-block;border:0;width:{w}px;height:{h}px;max-width:100%;" /></a>
      </div>

      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
             style="border:1px solid #e5e7eb;border-radius:12px;margin:0 0 20px;">
        <tr><td style="padding:12px 14px;">
          <table role="presentation" cellpadding="0" cellspacing="0"><tr>
            {thumb}
            <td style="vertical-align:middle;">
              <a href="{detail_link}" style="color:#111827;font-size:15px;font-weight:600;text-decoration:none;">{t}</a>
              <div style="color:#6b7280;font-size:13px;margin-top:3px;">{meta}</div>
            </td>
          </tr></table>
        </td></tr>
      </table>

      {sections}
    </div>
    """

    payload = {
        "from": settings.FEATURE_FROM_EMAIL,
        "to": [to_email],
        "reply_to": settings.UPDATE_EMAIL_REPLY_TO,
        "subject": subject,
        "html": body,
    }
    # Badge + icons travel inside the email as inline (CID) attachments, so they show
    # even where our image URLs aren't publicly reachable or remote images are blocked.
    from app.helpers.badge_render import render_icon_png

    attachments = []
    if inline_badge:
        attachments.append(
            {"filename": "bloghub-badge.png", "content": inline_badge, "content_id": "bloghub-badge"}
        )
    if inline_medal:
        attachments.append(
            {"filename": "bloghub-medal.png", "content": inline_medal, "content_id": "bloghub-medal"}
        )
    for name in icons_used:
        try:
            data = base64.b64encode(render_icon_png(name, 24 if name in ICON_SHARE_KEYS else 16)).decode()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Badge email: icon %s failed to render: %s", name, exc)
            continue
        attachments.append({"filename": f"{name}.png", "content": data, "content_id": f"icon-{name}"})
    if attachments:
        payload["attachments"] = attachments

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend badge email failed (%s): %s", resp.status_code, resp.text)
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend badge email error: %s", exc)
        return False


async def send_publication_resubmit_reminder(
    *,
    to_email: str | None,
    author_name: str | None,
    publication,
) -> bool:
    """Four weeks after a publication was submitted, ask the author to resubmit it.

    The feed ranks by submission date, so a month-old listing has drifted well down
    it. Resubmitting moves it back to the top — that is the whole point of the email,
    so the copy leads with it rather than with tidying up the listing's details.

    Sent once per publication and never repeated.

    Sent from the update-email address — this is product mail, not featured mail, so
    replies should land with the team that handles it.

    Returns True only if Resend accepted the message. The caller stamps the row on a
    True return, so a network error or a 4xx/5xx leaves the publication unstamped and
    the next tick retries it rather than silently dropping the reminder forever.
    """
    if not settings.RESEND_API_KEY or not to_email:
        return False

    pub_title = html.escape(publication.title or "your publication")
    greeting = f"Hi {html.escape(author_name)}," if author_name and author_name.strip() else "Hi,"
    detail_url = html.escape(_with_update_email_utm(_publication_detail_url(publication)))
    # Deep link into the submit modal with the URL pre-filled — the actual resubmit
    # path. Carries no auth of its own: the dashboard sends a signed-out visitor
    # through login and back, and the submit endpoint checks ownership server-side.
    #
    # `owner` is the id of the account this email was addressed to, carried purely as
    # a reference so the dashboard can compare it against whoever is signed in and say
    # "wrong account, switch" before showing a form they cannot submit. It grants
    # nothing — an id in a URL is not a credential, and every write still checks
    # ownership server-side against the bearer token.
    resubmit_url = html.escape(
        _with_update_email_utm(
            f"{settings.FRONTEND_URL}/dashboard"
            f"?resubmit={quote(publication.url, safe='')}"
            f"&owner={quote(str(publication.user_id), safe='')}"
        )
    )

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 8px;">{greeting}</p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        It&#39;s been a month since you submitted
        <a href="{detail_url}" style="color:#dc2626;text-decoration:none;font-weight:600;">{pub_title}</a>
        to BlogHub, and newer posts have pushed it down the feed.
      </p>
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        Resubmit it to bring it back to the top, in front of readers who missed it
        the first time. It takes a minute, and you can update the details while
        you&#39;re there.
      </p>
      <div style="margin-top:24px;text-align:center;">
        <a href="{resubmit_url}"
           style="display:inline-block;background:#dc2626;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          Resubmit and get back on top
        </a>
      </div>
    </div>
    """

    payload = {
        "from": settings.UPDATE_EMAIL_FROM_EMAIL,
        "to": [to_email],
        "reply_to": settings.UPDATE_EMAIL_REPLY_TO,
        "subject": f"Resubmit {publication.title} to get back on top",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend resubmit-reminder email failed (%s): %s", resp.status_code, resp.text)
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend resubmit-reminder email error: %s", exc)
        return False


async def send_publication_invite(
    *,
    to_email: str,
    sender_name: str | None,
    publication,
) -> bool:
    """Invite one person to a publication on BlogHub. Returns True if it went out.

    Goes to an address someone typed into a share box, so it is deliberately plain:
    who sent it, what they're recommending, one button, and a line about what BlogHub
    is. Reports success because the sender is waiting to be told whether it worked.

    Sent from the invite address on our own authenticated domain, never as the
    inviter — we send on their behalf, so nothing here depends on their mail setup or
    risks failing SPF/DKIM for their domain. Replies go to the team inbox.
    """
    if not settings.RESEND_API_KEY or not to_email:
        logger.warning("Publication invite skipped: RESEND_API_KEY or recipient missing.")
        return False

    pub_title = html.escape(publication.title or "a publication")
    pub_url = html.escape(_with_update_email_utm(_publication_detail_url(publication)))
    who = html.escape((sender_name or "").strip()) or "Someone"
    description = html.escape((publication.description or "").strip())
    description_html = (
        f'<p style="color:#6b7280;font-size:13px;line-height:1.6;margin:0 0 20px;">{description}</p>'
        if description
        else ""
    )

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">
        <strong>{who}</strong> thought you&#39;d enjoy <strong>{pub_title}</strong> on BlogHub.
      </p>
      {description_html}
      <div style="margin:0 0 24px;">
        <a href="{pub_url}"
           style="display:inline-block;background:#dc2626;color:#ffffff;font-size:14px;
                  font-weight:600;text-decoration:none;padding:12px 28px;border-radius:8px;">
          Read {pub_title}
        </a>
      </div>
      <p style="color:#6b7280;font-size:13px;line-height:1.6;margin:0;">
        BlogHub is a directory of independent publications. Join to upvote the ones you like
        and keep up with new publications as they&#39;re published.
      </p>
    </div>
    """

    payload = {
        "from": settings.INVITE_NOTIFY_EMAIL,
        "to": [to_email],
        "reply_to": settings.UPDATE_EMAIL_REPLY_TO,
        "subject": f"{who} shared {publication.title} with you",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend publication invite failed (%s): %s", resp.status_code, resp.text)
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend publication invite error: %s", exc)
        return False


async def send_featured_marketing_email(
    *,
    to_email: str,
    subject: str,
    body: str,
    button_text: str,
    link_url: str,
    unsubscribe_token: str,
    promo_url: str | None = None,
) -> None:
    """The announcement itself, to one subscriber.

    The author writes and approves plain text; we wrap it in minimal HTML here so the
    publication link is a single button, labelled with whatever text the author chose
    for it. Deliberately no cover image, title card, or category/author line — the
    message is the author's own words plus one button, nothing else competing for
    attention above the fold. The body is escaped, so nothing an author types can inject
    markup, and the button and the footer are rendered here rather than stored — an
    author editing the draft cannot break or delete either.

    Below a divider, well clear of the author's own content, `promo_url` adds BlogHub's
    "get featured yourself" line — the blast reaches every subscriber, so it is the best
    place we have to reach future buyers. Omitted when not supplied.

    Sent from the newsletter address, which is the sender subscribers already
    recognise. Never raises: one bad address must not stop the rest of the blast.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Featured marketing email skipped: RESEND_API_KEY not configured.")
        return

    unsubscribe_url = (
        f"{settings.BACKEND_URL}/api/users/unsubscribe-digest?token={unsubscribe_token}"
    )

    # The author's plain text, escaped and with newlines preserved.
    body_html = html.escape(body).replace("\n", "<br>")
    # link_url already carries the marketing-email UTM tag (added by the caller via
    # _with_marketing_email_utm) — the button is the only outbound link here.
    safe_link_url = html.escape(link_url)
    safe_button_text = html.escape(button_text)

    # Deliberately broad: the site's card rotates "business / Substack / services"
    # because buyers are not only publications. Text only, behind a hairline rule —
    # a styled block here would compete with the author's own button.
    promo_html = (
        '<p style="margin:32px 0 0;padding-top:20px;border-top:1px solid #f3f4f6;'
        'font-size:13px;color:#6b7280;line-height:1.6;">'
        "Want this spot for your business, newsletter, or services? "
        f'<a href="{html.escape(promo_url)}" style="color:#dc2626;text-decoration:none;'
        'font-weight:600;">Get featured on BlogHub</a>.'
        "</p>"
        if promo_url
        else ""
    )

    html_body = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"></head>'
        '<body style="margin:0;padding:0;background:#fff;'
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;\">"
        '<div style="max-width:520px;margin:48px auto;padding:0 24px;text-align:left;">'
        f'<p style="margin:0 0 28px;font-size:15px;color:#111827;line-height:1.7;">{body_html}</p>'
        f'<a href="{safe_link_url}" style="display:inline-block;background:#dc2626;color:#ffffff;'
        "font-size:14px;font-weight:600;text-decoration:none;padding:10px 22px;border-radius:8px;\">"
        f"{safe_button_text}</a>"
        f"{promo_html}"
        # Tighter above the unsubscribe line when the promo already opened a gap.
        f'<p style="margin:{20 if promo_html else 32}px 0 0;font-size:12px;color:#9ca3af;">'
        f'<a href="{html.escape(unsubscribe_url)}" style="color:#9ca3af;text-decoration:underline;">Unsubscribe</a>'
        "</p>"
        "</div></body></html>"
    )

    payload = {
        "from": settings.NEWSLETTER_FROM_EMAIL,
        "to": [to_email],
        "subject": subject,
        "html": html_body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning(
                "Resend featured marketing email failed (%s): %s", resp.status_code, resp.text
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend featured marketing email error: %s", exc)


async def send_update_email(
    *,
    to_email: str,
    name: str,
    subject: str,
    body: str,
    unsubscribe_token: str,
) -> bool:
    """A product-update campaign email, to one subscriber.

    Styled to read like a personal note from Arslan rather than a marketing template:
    the greeting and the admin's body render as plain text (a `pre` block with the
    system font), followed by a thin rule and a small muted-grey footer with a
    "Visit us at bloghub.app" line and a "click here" unsubscribe link. A plain-text
    alternative is sent alongside for clients that prefer it. Sent from
    `UPDATE_EMAIL_FROM_EMAIL` (Arslan personally), not the newsletter address.

    Unlike most helpers in this module, this returns True/False rather than swallowing
    the outcome silently: the batch loop records `sent`/`failed` per recipient, so it
    needs to know. It still never raises — a single bad address must not abort the batch.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Update email skipped: RESEND_API_KEY not configured.")
        return False

    unsubscribe_url = (
        f"{settings.BACKEND_URL}/api/users/unsubscribe-digest?token={unsubscribe_token}"
    )

    first_name = (name or "").split()[0] if name else "there"

    # Tag the "Visit us at" link so clicks from update emails are attributable and can
    # be told apart from the featured-announcement campaign in the site's analytics.
    site_url = _with_update_email_utm("https://bloghub.app")

    text_body = (
        f"Hi {first_name},\n\n"
        f"{body}\n\n"
        f"---\n"
        f"Visit us at {site_url}\n"
        f"To unsubscribe from these emails, visit: {unsubscribe_url}\n"
    )

    html_body = (
        f"<pre style='font-family:inherit;font-size:15px;white-space:pre-wrap;margin:0;'>"
        f"Hi {html.escape(first_name)},\n\n"
        f"{html.escape(body)}"
        f"</pre>"
        f"<hr style='border:none;border-top:1px solid #e5e7eb;margin:24px 0;'/>"
        f"<p style='font-size:12px;color:#9ca3af;margin:0 0 6px;'>"
        f"Visit us at <a href='{html.escape(site_url)}' style='color:#9ca3af;text-decoration:underline;text-decoration-color:#9ca3af;'>bloghub.app</a>"
        f"</p>"
        f"<p style='font-size:12px;color:#9ca3af;margin:0;'>"
        f"To unsubscribe from these emails, "
        f"<a href='{html.escape(unsubscribe_url)}' style='color:#9ca3af;text-decoration:underline;text-decoration-color:#9ca3af;'>click here</a>."
        f"</p>"
    )

    payload = {
        "from": settings.UPDATE_EMAIL_FROM_EMAIL,
        "to": [to_email],
        "reply_to": settings.UPDATE_EMAIL_REPLY_TO,
        "subject": subject,
        "html": html_body,
        "text": text_body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend update email failed (%s): %s", resp.status_code, resp.text)
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend update email error: %s", exc)
        return False


async def send_support_request(
    *,
    from_name: str,
    from_email: str,
    subject: str,
    message: str,
) -> bool:
    """Support enquiry from the featured-slot contact form. Returns True if sent.

    Unlike the other helpers here this reports failure, because the sender is waiting
    on the result and needs to be told if their message didn't get through.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Support email skipped: RESEND_API_KEY not configured.")
        return False

    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;">
      <h2 style="color:#111827;font-size:18px;margin:0 0 4px;">Support request</h2>
      <p style="color:#6b7280;font-size:13px;margin:0 0 16px;">
        Sent from the BlogHub featured-slot contact form.
      </p>
      <table style="font-size:14px;border-collapse:collapse;width:100%;">
        {_row("From", html.escape(from_name or "—"))}
        {_row("Email", html.escape(from_email))}
        {_row("Subject", html.escape(subject))}
      </table>
      <div style="margin-top:16px;padding:14px;background:#f9fafb;border-radius:8px;
                  color:#111827;font-size:14px;line-height:1.6;white-space:pre-wrap;">
        {html.escape(message)}
      </div>
    </div>
    """

    payload = {
        "from": settings.FEATURE_FROM_EMAIL,
        "to": [settings.FEATURE_NOTIFY_EMAIL],
        "reply_to": from_email,
        "subject": f"BlogHub support: {subject}",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend support email failed (%s): %s", resp.status_code, resp.text)
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend support email error: %s", exc)
        return False


async def send_weekly_digest(
    to_email: str,
    publications: list,
    unsubscribe_token: str,
    name: str | None = None,
    *,
    subject: str = "Top 5 posts this week",
    intro: str = "Here’s what was popular on BlogHub this week:",
    utm_content: str = "weekly_digest",
) -> None:
    """Best-effort weekly digest email listing publications.

    Used for both the "top" and "underrated" weekly digests — they share the same
    layout and unsubscribe flow, differing only in `subject` and `intro`.

    Never raises: if Resend is not configured or the request fails, we log a
    warning and return.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Weekly digest email skipped: RESEND_API_KEY not configured.")
        return

    def _publication_url(pub) -> str:
        return html.escape(_publication_detail_url(pub))

    frontend_url = html.escape(settings.FRONTEND_URL)

    def _row(i: int, pub) -> str:
        pub_url = _publication_url(pub)
        title = html.escape(pub.title or "")
        raw_desc = (pub.description or "").strip()
        desc = html.escape(raw_desc[:180].rsplit(" ", 1)[0] + "…") if len(raw_desc) > 180 else html.escape(raw_desc)
        desc_block = f'<p style="margin:6px 0 4px;font-size:14px;color:#374151;line-height:1.6;">{desc}</p>' if desc else '<p style="margin:0 0 4px;"></p>'
        author = getattr(pub, "author", None)
        author_name = (getattr(author, "name", None) or "").strip()
        byline_block = (
            f'<p style="margin:0 0 10px;font-size:13px;color:#6b7280;line-height:1.5;">'
            f'By {html.escape(author_name)}</p>'
            if author_name
            else ""
        )
        return (
            f'<tr><td style="padding:20px 0;">'
            f'<p style="margin:0 0 4px;font-size:15px;font-weight:600;color:#111827;line-height:1.5;">'
            f'&rarr; <a href="{pub_url}" style="color:#111827;text-decoration:none;">{title}</a>'
            f'</p>'
            f'{desc_block}'
            f'{byline_block}'
            f'<a href="{pub_url}" style="font-size:13px;color:#111827;text-decoration:underline;">Read the full post</a>'
            f'</td></tr>'
        )

    rows = "".join(_row(i, pub) for i, pub in enumerate(publications))

    unsubscribe_url = html.escape(
        f"{settings.BACKEND_URL}/api/users/unsubscribe-digest?token={unsubscribe_token}"
    )

    body = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"></head>'
        '<body style="margin:0;padding:0;background:#fff;font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;">'
        '<div style="max-width:520px;margin:48px auto;padding:0 24px;text-align:left;">'
        f'<p style="margin:0 0 4px;font-size:15px;color:#111827;line-height:1.6;">Hey {html.escape(name) if name and name.strip() else "there"},</p>'
        f'<p style="margin:8px 0 16px;font-size:15px;color:#111827;line-height:1.6;">{html.escape(intro)}</p>'
        f'<table cellpadding="0" cellspacing="0" border="0" width="100%">{rows}</table>'
        '<p style="margin:32px 0 0;font-size:14px;color:#111827;line-height:1.6;">'
        f'Reach a 4x wider audience by using <a href="https://blog2video.app?utm_source=bloghub&amp;utm_medium=email&amp;utm_campaign=blog2video&amp;utm_content={html.escape(utm_content)}" style="color:#111827;text-decoration:underline;">Blog2Video</a>'
        '</p>'
        f'<p style="margin:24px 0 0;font-size:12px;color:#9ca3af;">'
        f'<a href="{unsubscribe_url}" style="color:#9ca3af;text-decoration:underline;">Unsubscribe</a>'
        '</p>'
        '</div></body></html>'
    )

    payload = {
        "from": settings.NEWSLETTER_FROM_EMAIL,
        "to": [to_email],
        "subject": subject,
        "html": body,
    }

    logger.info("Weekly digest HTML size: %d bytes", len(body.encode()))

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend weekly digest email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend weekly digest email error: %s", exc)


async def send_blog2video_promo(
    to_email: str,
    unsubscribe_token: str,
    name: str | None = None,
) -> None:
    """Best-effort Blog2Video promo email.

    Shares the same minimal, no-frills layout and unsubscribe flow as the weekly
    digest. Never raises: if Resend is not configured or the request fails, we log
    a warning and return.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Blog2Video promo email skipped: RESEND_API_KEY not configured.")
        return

    unsubscribe_url = html.escape(
        f"{settings.BACKEND_URL}/api/users/unsubscribe-digest?token={unsubscribe_token}"
    )
    greeting = html.escape(name) if name and name.strip() else "there"

    body = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"></head>'
        '<body style="margin:0;padding:0;background:#fff;font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;">'
        '<div style="max-width:520px;margin:48px auto;padding:0 24px;text-align:left;">'
        f'<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">Hey {greeting},</p>'
        '<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">'
        '<a href="https://blog2video.app?utm_source=bloghub&amp;utm_medium=email&amp;utm_campaign=blog2video&amp;utm_content=blog2video_promo" style="color:#111827;text-decoration:underline;">Blog2video.app</a> '
        'turns your blog posts into branded videos and helps you grow your external traffic by 4x.</p>'
        '<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">'
        'Users report a 70% increase in new subscribers in the first week of sharing video content.</p>'
        '<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">'
        'You get a custom video in your own branding, with your own voice, made from a post you already wrote.</p>'
        '<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">'
        'Give it a try at <a href="https://blog2video.app?utm_source=bloghub&amp;utm_medium=email&amp;utm_campaign=blog2video&amp;utm_content=blog2video_promo" style="color:#111827;text-decoration:underline;">blog2video.app</a></p>'
        '<p style="margin:24px 0 0;font-size:15px;color:#111827;line-height:1.6;">Arslan, bloghub.app</p>'
        f'<p style="margin:24px 0 0;font-size:12px;color:#9ca3af;">'
        f'<a href="{unsubscribe_url}" style="color:#9ca3af;text-decoration:underline;">Unsubscribe</a>'
        '</p>'
        '</div></body></html>'
    )

    payload = {
        "from": settings.NO_REPLY_FROM_EMAIL,
        "to": [to_email],
        "subject": "Get 4x wider reach for your blog",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend Blog2Video promo email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend Blog2Video promo email error: %s", exc)


async def send_notestack_promo(
    to_email: str,
    unsubscribe_token: str,
    name: str | None = None,
) -> None:
    """Best-effort Notestack promo email — alternates weekly with the Blog2Video promo.

    Shares the same minimal, no-frills layout and unsubscribe flow as the weekly
    digest. Never raises: if Resend is not configured or the request fails, we log
    a warning and return.
    """
    if not settings.RESEND_API_KEY:
        logger.warning("Notestack promo email skipped: RESEND_API_KEY not configured.")
        return

    unsubscribe_url = html.escape(
        f"{settings.BACKEND_URL}/api/users/unsubscribe-digest?token={unsubscribe_token}"
    )
    greeting = html.escape(name) if name and name.strip() else "there"

    body = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"></head>'
        '<body style="margin:0;padding:0;background:#fff;font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;">'
        '<div style="max-width:520px;margin:48px auto;padding:0 24px;text-align:left;">'
        f'<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">Hey {greeting},</p>'
        '<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">'
        'Every post you&#39;ve written is a star, and most of them are drifting in the dark.</p>'
        '<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">'
        'Notestack puts your archive back in orbit. Ask questions of everything you&#39;ve published and get '
        'answers traced to your own words. Turn any post into a two-host podcast without recording. Spin one '
        'piece into a launch kit for every platform, in your voice.</p>'
        '<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">'
        'Built for writers who publish, not just take notes. Liftoff is free.</p>'
        '<p style="margin:0 0 16px;font-size:15px;color:#111827;line-height:1.6;">'
        'Start free at <a href="https://notestack.ai?utm_source=bloghub&amp;utm_medium=email&amp;utm_campaign=notestack&amp;utm_content=notestack_promo" style="color:#111827;text-decoration:underline;">notestack.ai</a></p>'
        '<p style="margin:24px 0 0;font-size:15px;color:#111827;line-height:1.6;">Arslan</p>'
        f'<p style="margin:24px 0 0;font-size:12px;color:#9ca3af;">'
        f'<a href="{unsubscribe_url}" style="color:#9ca3af;text-decoration:underline;">Unsubscribe</a>'
        '</p>'
        '</div></body></html>'
    )

    payload = {
        "from": settings.NO_REPLY_FROM_EMAIL,
        "to": [to_email],
        "subject": "Google killed NotebookLM but don't worry we got you covered",
        "html": body,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend Notestack promo email failed (%s): %s", resp.status_code, resp.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Resend Notestack promo email error: %s", exc)


async def send_auth_code_email(*, to_email: str, code: str, purpose: str) -> bool:
    """Email a 6-digit sign-in code. Returns True if Resend accepted it.

    ``purpose`` is "signup" or "password_reset". Sent from the no-reply address, since
    nothing useful can come of a reply. The code is also in the subject so it shows in
    the notification preview and can be typed without opening the email.
    """
    if not settings.RESEND_API_KEY:
        # Local development without a Resend key: print the code so the flow can still
        # be tested. Never in production, where a missing key must fail the request.
        if "localhost" in settings.FRONTEND_URL or "127.0.0.1" in settings.FRONTEND_URL:
            logger.warning("RESEND_API_KEY not set; %s code for %s is %s", purpose, to_email, code)
            return True
        logger.warning("Auth code email skipped: RESEND_API_KEY not configured.")
        return False

    if purpose == "password_reset":
        subject = f"{code} is your BlogHub password reset code"
        intro = "Use this code to reset your BlogHub password."
        outro = "If you didn&#39;t ask to reset your password, you can ignore this email. Your password won&#39;t change."
    else:
        subject = f"{code} is your BlogHub verification code"
        intro = "Use this code to finish creating your BlogHub account."
        outro = "If you didn&#39;t try to sign up for BlogHub, you can ignore this email."

    safe_code = html.escape(code)
    body = f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:480px;margin:0 auto;">
      <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 16px;">{intro}</p>
      <p style="font-size:32px;font-weight:700;letter-spacing:8px;color:#111827;margin:0 0 16px;
                font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;">{safe_code}</p>
      <p style="color:#6b7280;font-size:13px;line-height:1.6;margin:0 0 8px;">
        The code expires in 10 minutes.
      </p>
      <p style="color:#6b7280;font-size:13px;line-height:1.6;margin:0;">{outro}</p>
    </div>
    """

    return await _post_resend(
        {
            "from": settings.NO_REPLY_FROM_EMAIL,
            "to": [to_email],
            "subject": subject,
            "html": body,
        },
        f"auth code ({purpose})",
    )
