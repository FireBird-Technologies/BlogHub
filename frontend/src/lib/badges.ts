import type { Badge } from "../types/models";
import { formatCategoryDisplay } from "../constants/categories";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTHS_LONG = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

/** Parse a YYYY-MM-DD date without a timezone shift. */
function parts(iso: string): [number, number, number] {
  const [y, m, d] = iso.split("-").map(Number);
  return [y, m, d];
}

export function monthLabel(iso: string, long = false): string {
  const [y, m] = parts(iso);
  return `${(long ? MONTHS_LONG : MONTHS)[m - 1]} ${y}`;
}

export function dayLabel(iso: string): string {
  const [y, m, d] = parts(iso);
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

export function rangeLabel(startIso: string, endIso: string): string {
  const [sy, sm, sd] = parts(startIso);
  const [ey, em, ed] = parts(endIso);
  const start = sy === ey ? `${MONTHS[sm - 1]} ${sd}` : `${MONTHS[sm - 1]} ${sd}, ${sy}`;
  return `${start} – ${MONTHS[em - 1]} ${ed}, ${ey}`;
}

/** Start of a date range, e.g. "Nov 24" — the year is left off when it matches the end's. */
export function rangeStartLabel(startIso: string, endIso: string): string {
  const full = dayLabel(startIso);
  return startIso.slice(0, 4) === endIso.slice(0, 4) ? full.replace(/, \d{4}$/, "") : full;
}

/** Human name of the award, e.g. "Top in Marketing for Sep 2026". */
export function badgeAwardName(b: Badge): string {
  if (b.type === "day") return "Top Blog of the Day";
  if (b.type === "month") return badgeDescription(b);
  return "Featured on BlogHub";
}

/** When the award was for, e.g. "Nov 25, 2026" / "October 2026" / "Nov 27 – Dec 3, 2026". */
export function badgePeriodLabel(b: Badge): string {
  if (b.type === "day") return dayLabel(b.period_start);
  if (b.type === "month") return monthLabel(b.period_start, true);
  return rangeLabel(b.period_start, b.period_end);
}

/** Short award type for the small list badge: "Daily" / "Monthly" / "Featured". */
export function badgeTypeLabel(b: Badge): string {
  return b.type === "day" ? "Daily" : b.type === "month" ? "Monthly" : "Featured";
}

/** The award's description, used everywhere it's spelled out (prizes, details page,
 *  sidebar, badge page, tooltips): "Top Blog of the Day" / "Top in Tech for Sep 2026"
 *  (same for 1st, 2nd and 3rd — the medal shows the rank) / "Featured Publication".
 *  Mirrors award_label in backend/app/helpers/badge_render.py. */
export function badgeDescription(b: Badge): string {
  if (b.type === "day") return "Top Blog of the Day";
  if (b.type === "featured") return "Featured Publication";
  const raw = b.category ?? b.publication?.category;
  const when = badgeShortDate(b);
  return raw ? `Top in ${formatCategoryDisplay(raw)} for ${when}` : `Top of the Month for ${when}`;
}

/** Whether `badgeDescription` already includes the date (monthly awards). */
export function badgeHasDateInText(b: Badge): boolean {
  return b.type === "month";
}

/** Description plus the date where it isn't already in the text:
 *  "Top in Tech for Sep 2026" / "Top Blog of the Day · Aug 13" / "Featured Publication · Nov 2026". */
export function badgeSummary(b: Badge): string {
  return badgeHasDateInText(b) ? badgeDescription(b) : `${badgeDescription(b)} · ${badgeShortDate(b)}`;
}

/** Compact date for the small list badge, e.g. "Nov 25" (day) or "Oct 2026". */
export function badgeShortDate(b: Badge): string {
  const [y, m, d] = parts(b.period_start);
  return b.type === "day" ? `${MONTHS[m - 1]} ${d}` : `${MONTHS[m - 1]} ${y}`;
}

export function withTheme(url: string, theme: "light" | "dark"): string {
  return url.replace(/theme=(light|dark)/g, `theme=${theme}`);
}

export interface BadgeShareTarget {
  name: string;
  href: string;
  key: string;
}

/** The full post text: caption + hashtags (the link is passed separately where possible). */
export function defaultBadgePost(b: Badge): string {
  return `${b.caption} ${b.hashtags.map((t) => `#${t}`).join(" ")}`;
}

/** Intent URLs for every network with a web share endpoint, prefilled with `text`. */
export function badgeShareTargets(b: Badge, text: string): BadgeShareTarget[] {
  const url = b.share_url;
  const u = encodeURIComponent(url);
  const withUrl = encodeURIComponent(`${text} ${url}`);
  const t = encodeURIComponent(text);
  return [
    { key: "x", name: "X", href: `https://twitter.com/intent/tweet?text=${t}&url=${u}` },
    { key: "linkedin", name: "LinkedIn", href: `https://www.linkedin.com/feed/?shareActive=true&text=${withUrl}` },
    { key: "facebook", name: "Facebook", href: `https://www.facebook.com/sharer/sharer.php?u=${u}` },
    { key: "whatsapp", name: "WhatsApp", href: `https://wa.me/?text=${withUrl}` },
    { key: "threads", name: "Threads", href: `https://www.threads.net/intent/post?text=${withUrl}` },
    { key: "bluesky", name: "Bluesky", href: `https://bsky.app/intent/compose?text=${withUrl}` },
    { key: "reddit", name: "Reddit", href: `https://www.reddit.com/submit?url=${u}&title=${encodeURIComponent(b.caption)}` },
    { key: "telegram", name: "Telegram", href: `https://t.me/share/url?url=${u}&text=${t}` },
    {
      key: "email",
      name: "Email",
      href: `mailto:?subject=${encodeURIComponent(b.caption)}&body=${withUrl}`,
    },
  ];
}
