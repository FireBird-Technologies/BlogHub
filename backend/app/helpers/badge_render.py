"""Render award badges as SVG (vector, system-font fallback) or PNG (Geist, pixel-exact).

PNG is the canonical embeddable format: it renders identically in browsers, email
clients (Gmail/Outlook drop SVG), beehiiv, Ghost and WordPress. Badges never change
after they're awarded, so rendered bytes are cached in-process forever.
"""

from __future__ import annotations

import html
import math
from functools import lru_cache
from pathlib import Path

import resvg_py

BADGE_WIDTH = 220  # every badge is the same size: medal on top, award, then the publication title
BADGE_HEIGHT = 250
PNG_ZOOM = 3  # 660×750 px — crisp on retina screens at the 220×250 display size

SIZES = {"sm": 0.8, "md": 1.0, "lg": 1.4}
THEMES = ("light", "dark")

_FONT_DIR = str(Path(__file__).resolve().parent.parent / "assets" / "fonts")
_FONT_STACK = "Geist, Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"

BRAND = "#dc1f33"

# Bump when the badge artwork changes: it's part of every image URL, so browsers and
# CDNs holding the year-long cached old artwork fetch the new one.
DESIGN_VERSION = 29

# ── award emblems ─────────────────────────────────────────────────────────────
# Every award is the same medal (framed hexagon on a ribbon) so they read as one
# family; frame colour, ribbon colour and the mark in the middle tell them apart.
# Built like the app's gloss system: flat fills only — a darker copy of each shape
# 1.5px lower is the bottom edge, a faint white arc is the top lip. No gradients.
# Mirrored in frontend/src/components/badges/BadgeEmblem.tsx — keep the two in sync.

EMBLEM_W, EMBLEM_H = 48, 56

_GRAPHITE = "#12141B"
_GRAPHITE_EDGE = "#000000"
_RED = "#DC1F33"
_RED_EDGE = "#B91527"
_AMBER = "#F5A40B"
_AMBER_EDGE = "#C87D00"

# rank -> (frame, frame edge, ink)
_MONTH_COLORS = {
    1: ("#F5A40B", "#C87D00", "#B86E00"),
    2: ("#C3CBD6", "#7F8A9B", "#4E5868"),
    3: ("#BF7A3F", "#8A4F20", "#7A4318"),
}


def _pt(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def _star(cx: float, cy: float, r: float) -> str:
    return " ".join(
        "{:.2f},{:.2f}".format(*_pt(cx, cy, r if i % 2 == 0 else r * 0.45, 36 * i - 90))
        for i in range(10)
    )


def _hexagon(cx: float, cy: float, r: float) -> str:
    return " ".join("{:.2f},{:.2f}".format(*_pt(cx, cy, r, d)) for d in (-90, -30, 30, 90, 150, 210))


def _medal(frame: str, edge: str, ribbon: str, ribbon_edge: str, mark: str, rim: str | None = None) -> str:
    """The shared medal: ribbon tails, a framed hexagon (bottom edge + top lip) and a
    white face holding `mark`, centred on (24, 22). `rim` outlines a dark frame so it
    still reads on dark backgrounds."""
    rim_svg = (
        f'<polygon points="{_hexagon(24, 22.75, 17.5)}" fill="{rim}" stroke="{rim}" stroke-width="7" '
        f'stroke-linejoin="round"/>'
        if rim
        else ""
    )
    return f"""
    <polygon points="14.5,31 22,34 18,53 15.5,49.5 11.5,51" fill="{ribbon}"/>
    <polygon points="33.5,31 26,34 30,53 32.5,49.5 36.5,51" fill="{ribbon_edge}"/>{rim_svg}
    <polygon points="{_hexagon(24, 23.5, 17.5)}" fill="{edge}" stroke="{edge}" stroke-width="4" stroke-linejoin="round"/>
    <polygon points="{_hexagon(24, 22, 17.5)}" fill="{frame}" stroke="{frame}" stroke-width="4" stroke-linejoin="round"/>
    <polygon points="{_hexagon(24, 22, 12.5)}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="2.5" stroke-linejoin="round"/>
    <polyline points="10.2,13 24,5 37.8,13" fill="none" stroke="#FFFFFF" stroke-opacity="0.45"
              stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>{mark}"""


def _day_emblem() -> str:
    """Brand-red frame, graphite ribbon, red star."""
    mark = (
        f'<polygon points="{_star(24, 22.6, 8)}" fill="{_RED}" stroke="{_RED}" '
        f'stroke-width="0.8" stroke-linejoin="round"/>'
    )
    return _medal(_RED, _RED_EDGE, _GRAPHITE, _GRAPHITE_EDGE, mark)


def _month_emblem(rank: int) -> str:
    """Gold / silver / bronze frame, graphite ribbon, rank number."""
    frame, edge, ink = _MONTH_COLORS.get(rank, _MONTH_COLORS[1])
    mark = (
        f'<text x="24" y="27.6" text-anchor="middle" font-family="{_FONT_STACK}" font-weight="800" '
        f'font-size="15" fill="{ink}">{rank}</text>'
    )
    return _medal(frame, edge, _GRAPHITE, _GRAPHITE_EDGE, mark)


# Bold serif "F" (the featured banner's mark) as a path — Geist is the only bundled
# font, so a text glyph couldn't be serif. Mirrors SERIF_F in BadgeEmblem.tsx.
_SERIF_F = "17.6,15.5 30.2,15.5 30.5,19.2 29.7,19.2 28.9,17.4 23.2,17.0 23.2,21.4 26.4,21.4 26.9,19.9 27.6,19.9 27.6,24.6 26.9,24.6 26.4,23.1 23.2,23.1 23.2,27.6 25.0,28.0 25.0,28.6 17.6,28.6 17.6,28.0 19.6,27.6 19.6,16.5 17.6,16.1"


def _featured_emblem() -> str:
    """Graphite frame with an amber rim, amber ribbon, golden serif "F"."""
    mark = (
        f'<polygon points="{_SERIF_F}" fill="{_AMBER}" stroke="{_AMBER}" '
        f'stroke-width="0.4" stroke-linejoin="round"/>'
    )
    return _medal(_GRAPHITE, _GRAPHITE_EDGE, _AMBER, _AMBER_EDGE, mark, rim=_AMBER)


def _emblem_svg(badge) -> str:
    """The award's emblem drawn in its own 48×56 box at the origin."""
    if badge.type == "day":
        return _day_emblem()
    if badge.type == "featured":
        return _featured_emblem()
    return _month_emblem(badge.rank)


_MONTHS_SHORT = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def badge_texts(badge) -> tuple[str, str]:
    """(subline, title) for a badge. The title is the big line ("Top in Tech for Sep
    2026"); the subline is the line under it, always ending in "BLOGHUB"."""
    ps = badge.period_start
    if badge.type == "day":
        return f"{_MONTHS_SHORT[ps.month - 1]} {ps.day}, {ps.year} · BLOGHUB", "Top Blog of the Day"
    if badge.type == "month":
        category = (badge.category or "Publication").upper()
        return f"{category} · BLOGHUB", award_label(badge, badge.category)
    return f"{_MONTHS_SHORT[ps.month - 1]} {ps.year} · BLOGHUB", "Featured Publication"


def badge_alt_text(badge) -> str:
    if badge.type == "day":
        return f"Top Blog of the Day on BlogHub ({badge.period_start.strftime('%b %d, %Y')})"
    if badge.type == "month":
        return f"{award_label(badge, badge.category)} on BlogHub"
    return f"Featured on BlogHub ({badge.period_start.strftime('%B %Y')})"


def _fit_font_size(text: str, max_width: float, preferred: float, *, bold: bool = True) -> float:
    # Conservative average glyph width for Geist/Helvetica bold; shrink to fit.
    per_char = 0.535 if bold else 0.5
    width = len(text) * per_char * preferred
    if width <= max_width:
        return preferred
    return max(10.0, round(preferred * max_width / width, 1))


# Advance widths (em) of Geist at weight 700, for sizing each badge to its text.
_GEIST_BOLD_W = dict(zip(' !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~·…–', [0.228, 0.257, 0.39, 0.589, 0.67, 0.825, 0.706, 0.203, 0.323, 0.323, 0.422, 0.57, 0.236, 0.417, 0.236, 0.522, 0.693, 0.449, 0.653, 0.65, 0.656, 0.671, 0.627, 0.544, 0.664, 0.631, 0.311, 0.311, 0.55, 0.552, 0.55, 0.591, 0.962, 0.73, 0.703, 0.734, 0.716, 0.622, 0.604, 0.738, 0.721, 0.3, 0.627, 0.689, 0.589, 0.915, 0.75, 0.776, 0.672, 0.769, 0.697, 0.681, 0.599, 0.703, 0.73, 1.015, 0.688, 0.631, 0.594, 0.39, 0.501, 0.39, 0.461, 0.561, 0.278, 0.594, 0.634, 0.598, 0.634, 0.605, 0.447, 0.634, 0.611, 0.281, 0.331, 0.647, 0.313, 0.9, 0.611, 0.618, 0.634, 0.634, 0.425, 0.57, 0.445, 0.607, 0.609, 0.849, 0.65, 0.586, 0.583, 0.408, 0.294, 0.408, 0.523, 0.236, 0.695, 0.595]))

# Award accents: (light-theme text, light tint, dark-theme text, card bar)
_ACCENTS = {
    "day": ("#DC1F33", "#FFF1F2", "#FB6470", "#DC1F33"),
    ("month", 1): ("#B86E00", "#FEF4E1", "#FBBF24", "#F5A40B"),
    ("month", 2): ("#4E5868", "#EEF1F5", "#C3CBD6", "#7F8A9B"),
    ("month", 3): ("#8A4F20", "#F7EBDF", "#D9995F", "#BF7A3F"),
    "featured": ("#C87D00", "#12141B", "#F5A40B", "#12141B"),
}


def _accent(badge) -> tuple[str, str, str, str]:
    if badge.type == "month":
        return _ACCENTS.get(("month", badge.rank), _ACCENTS[("month", 1)])
    return _ACCENTS.get(badge.type, _ACCENTS["day"])


def award_label(badge, category: str | None = None) -> str:
    """Award description: "Top Blog of the Day" / "Top in Tech for Sep 2026" (same for 1st,
    2nd and 3rd — the medal shows the rank) / "Featured Publication". `category`
    overrides the badge's (used to pass a trimmed one). Mirrors badgeDescription in
    frontend/src/lib/badges.ts."""
    if badge.type == "day":
        return "Top Blog of the Day"
    if badge.type == "month":
        category = category or _badge_category(badge)
        when = _period_short(badge)
        return f"Top in {category} for {when}" if category else f"Top of the Month for {when}"
    return "Featured Publication"


def _badge_category(badge) -> str | None:
    """The award's category, else the publication's — only if the publication is already
    loaded (reading `badge.publication` could otherwise trigger a lazy DB load)."""
    if badge.category:
        return badge.category
    pub = badge.__dict__.get("publication")
    return getattr(pub, "category", None) if pub is not None else None


def _text_width(text: str, size: float, tracking: float) -> float:
    return sum(_GEIST_BOLD_W.get(ch, 0.62) * size + tracking for ch in text)


def _fit(text: str, size: float, tracking: float, max_w: float) -> str:
    """Trim `text` with an ellipsis until it fits `max_w`."""
    if _text_width(text, size, tracking) <= max_w:
        return text
    while text and _text_width(f"{text}…", size, tracking) > max_w:
        text = text[:-1].rstrip(" &,-|")
    return f"{text}…"


def badge_size(badge, scale: float = 1.0) -> tuple[int, int]:
    """Rendered (width, height) of a badge at `scale` (every badge is the same size)."""
    return round(BADGE_WIDTH * scale), round(BADGE_HEIGHT * scale)


def _emblem_at(badge, x: float, y: float, height: float) -> str:
    """The emblem drawn with its top-left at (x, y), scaled to `height`."""
    return f'<g transform="translate({x:.2f} {y:.2f}) scale({height / EMBLEM_H:.4f})">{_emblem_svg(badge)}</g>'


def render_badge_svg(badge, theme: str = "light") -> str:
    """The badge (plain white in the light theme): the medal, the award name under it, the date and category
    ("Aug 13, 2026 | Tech", day/featured only — monthly labels already say both), the
    publication's title, and a small BLOGHUB mark."""
    theme = theme if theme in THEMES else "light"
    w, h = BADGE_WIDTH, BADGE_HEIGHT
    cx = w / 2
    if theme == "dark":
        ink, muted, sep, brand, title_ink = "#FFFFFF", "#9A9FAC", "#4D5261", "#FB6470", "#CDD0D8"
        # Dark sites: a dark card so the light text has something to sit on.
        card = f'<rect x="0.75" y="0.75" width="{w - 1.5}" height="{h - 1.5}" rx="20" ry="20" fill="#12141B" stroke="#2A2D37" stroke-width="1.5"/>'
    else:
        ink, muted, sep, brand, title_ink = "#12141B", "#12141B", "#CDD0D8", BRAND, "#12141B"  # all text black
        # Light: plain solid white (not transparent — dark viewers/sites would show the
        # transparency as black behind the black text). No border, disc or rounded card.
        card = f'<rect x="0" y="0" width="{w}" height="{h}" fill="#FFFFFF"/>'

    label = award_label(badge)
    label_size = 19.0
    max_w = w - 28
    while label_size > 12 and _text_width(label, label_size, -0.3) > max_w:
        label_size -= 0.5
    category = _badge_category(badge)
    if badge.type == "month" and category and _text_width(label, label_size, -0.3) > max_w:
        # Still too long at the smallest size: trim the category, keep "for Sep 2026".
        room = max_w - _text_width(award_label(badge, "X"), label_size, -0.3) + _text_width("X", label_size, -0.3)
        label = award_label(badge, _fit(category, label_size, -0.3, room))

    period = _period_short(badge)
    meta_size, meta_track = 12.0, 0.1
    if badge.type == "month":
        meta = ""  # the label already says the category and month
    else:
        sep_w = _text_width("  |  ", meta_size, meta_track)
        if category:
            room = w - 28 - _text_width(period, meta_size, meta_track) - sep_w
            category = _fit(category, meta_size, meta_track, room)
        meta = f'<tspan fill="{muted}">{html.escape(period)}</tspan>'
        if category:
            meta += f'<tspan fill="{sep}">  |  </tspan><tspan fill="{muted}">{html.escape(category)}</tspan>'

    # The publication's title (up to two lines) under the award, so an embedded badge
    # says what it was awarded to. Only if the publication is already loaded.
    pub = badge.__dict__.get("publication")
    title_size = 12.5
    title_lines = _wrap_width(getattr(pub, "title", "") or "", title_size, w - 28, 2)
    y = 176 if meta else 156  # baseline of the last line above the title
    title_svg = "".join(
        f'<text x="{cx}" y="{y + 22 + i * 16}" text-anchor="middle" font-family="{_FONT_STACK}" '
        f'font-weight="600" font-size="{title_size}" fill="{title_ink}">{html.escape(line)}</text>'
        for i, line in enumerate(title_lines)
    )

    medal_h = 92
    medal_w = EMBLEM_W * medal_h / EMBLEM_H
    alt = html.escape(badge_alt_text(badge))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{alt}">
  <title>{alt}</title>
  {card}
  {_emblem_at(badge, cx - medal_w / 2, 31, medal_h)}
  <text x="{cx}" y="156" text-anchor="middle" font-family="{_FONT_STACK}" font-weight="800"
        font-size="{label_size}" letter-spacing="-0.3" fill="{ink}">{html.escape(label)}</text>
  {f'<text x="{cx}" y="176" text-anchor="middle" font-family="{_FONT_STACK}" font-weight="600" font-size="{meta_size}" letter-spacing="{meta_track}" xml:space="preserve">{meta}</text>' if meta else ""}
  {title_svg}
  <text x="{cx}" y="{h - 14}" text-anchor="middle" font-family="{_FONT_STACK}" font-weight="800"
        font-size="9.5" letter-spacing="1.8" fill="{brand}">BLOGHUB</text>
</svg>"""


def _wrap_width(text: str, size: float, max_w: float, max_lines: int) -> list[str]:
    """Word-wrap `text` by measured width; the last line gets an ellipsis if text is left."""
    words, lines, line = text.split(), [], ""
    for i, word in enumerate(words):
        candidate = f"{line} {word}".strip()
        if _text_width(candidate, size, 0) <= max_w:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = word
        if len(lines) == max_lines - 1:
            # Last allowed line: everything left, trimmed to fit.
            rest = " ".join(words[i:])
            return lines + [_fit(rest, size, 0, max_w)]
    if line:
        lines.append(_fit(line, size, 0, max_w))
    return lines


def _period_short(badge) -> str:
    """"Aug 13, 2026" for a day, "Sep 2026" for a month or a featured slot."""
    ps = badge.period_start
    if badge.type == "day":
        return f"{ps.strftime('%b')} {ps.day}, {ps.year}"
    return f"{ps.strftime('%b')} {ps.year}"


@lru_cache(maxsize=2048)
def _png_cached(svg: str, zoom: float) -> bytes:
    return bytes(
        resvg_py.svg_to_bytes(
            svg_string=svg,
            font_dirs=[_FONT_DIR],
            skip_system_fonts=True,
            font_family="Geist",
            sans_serif_family="Geist",
            zoom=zoom,
        )
    )


def render_badge_png(badge, theme: str = "light", size: str = "md") -> bytes:
    scale = SIZES.get(size, 1.0)
    return _png_cached(render_badge_svg(badge, theme), PNG_ZOOM * scale)


# ── social cards (link previews + image posts) ────────────────────────────────

SOCIAL_FORMATS = {"landscape": (1200, 630), "square": (1080, 1080)}

def _wrap(text: str, max_chars: int, max_lines: int) -> list[str]:
    words, lines, line = (text or "").split(), [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if len(candidate) <= max_chars:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = word if len(word) <= max_chars else word[: max_chars - 1] + "…"
        if len(lines) == max_lines:
            break
    if line and len(lines) < max_lines:
        lines.append(line)
    if len(lines) == max_lines and " ".join(lines) != " ".join(words):
        last = lines[-1]
        if len(last) >= max_chars:
            cut = last[: max_chars - 1]
            last = cut.rsplit(" ", 1)[0] if " " in cut else cut
        lines[-1] = last.rstrip(" ,.:;–-") + "…"
    return lines


def social_meta_line(badge, pub) -> str:
    ps, pe = badge.period_start, badge.period_end
    if badge.type == "day":
        period = f"{ps.strftime('%b')} {ps.day}, {ps.year}"
    elif badge.type == "month":
        period = ps.strftime("%B %Y")
    else:
        period = f"{ps.strftime('%b')} {ps.day} – {pe.strftime('%b')} {pe.day}, {pe.year}"
    return f"{period} | {pub.category}" if pub.category else period


def _pill(text: str, x: float, y: float, size: float, fg: str, bg: str, *, anchor: str = "start") -> str:
    """A rounded label (award name) — `x` is its left edge, or its centre when anchor=middle."""
    track = size * 0.12
    w = _text_width(text, size, track) + size * 2.2
    h = size * 2.1
    left = x - w / 2 if anchor == "middle" else x
    return (
        f'<rect x="{left:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h / 2:.1f}" fill="{bg}"/>'
        f'<text x="{left + w / 2:.1f}" y="{y + h / 2 + size * 0.36:.1f}" text-anchor="middle" '
        f'font-family="{_FONT_STACK}" font-weight="700" font-size="{size}" letter-spacing="{track:.2f}" '
        f'fill="{fg}">{html.escape(text)}</text>'
    )


def _medal_panel(badge, x: float, y: float, w: float, h: float) -> str:
    """The card's visual: a big medal centred in the (x, y, w, h) area, straight on the
    card's white — no coloured panel behind it, and never the publication cover."""
    medal_h = min(h * 0.62, w * 0.62 * EMBLEM_H / EMBLEM_W)
    medal_w = EMBLEM_W * medal_h / EMBLEM_H
    return _emblem_at(badge, x + (w - medal_w) / 2, y + (h - medal_h) / 2, medal_h)


def render_social_card_svg(badge, pub, fmt: str = "landscape") -> str:
    """Link-preview / image-post card: wordmark, award pill, the publication's title and
    meta on one side; a big medal on the other (no publication cover)."""
    width, height = SOCIAL_FORMATS.get(fmt, SOCIAL_FORMATS["landscape"])
    esc = html.escape
    accent, tint, _, _ = _accent(badge)
    # Date | category, with a lighter, spaced-out divider (text elements use xml:space).
    meta = esc(social_meta_line(badge, pub)).replace(" | ", '<tspan fill="#CDD0D8">  |  </tspan>')
    eyebrow = award_label(badge).upper()
    ink, muted, faint = "#12141B", "#6C7180", "#9A9FAC"
    parts: list[str] = [f'<rect width="{width}" height="{height}" fill="#FFFFFF"/>']  # pure white, no top bar

    if fmt == "square":
        cx = width / 2
        parts.append(
            f'<text x="{cx}" y="112" text-anchor="middle" font-family="{_FONT_STACK}" font-weight="800" '
            f'font-size="38" letter-spacing="-0.8" fill="{BRAND}">BlogHub</text>'
        )
        parts.append(_medal_panel(badge, 90, 160, 900, 440))
        parts.append(_pill(eyebrow, cx, 650, 22, accent, "#FFFFFF" if badge.type == "featured" else tint, anchor="middle"))
        if badge.type == "featured":  # the dark tint makes a poor pill — use a hairline one
            parts[-1] = parts[-1].replace('fill="#FFFFFF"/>', 'fill="#FFFFFF" stroke="#E3E5EA" stroke-width="2"/>', 1)
        title_lines = _wrap(pub.title, 30, 2)
        ty = 780
        for i, line in enumerate(title_lines):
            parts.append(
                f'<text x="{cx}" y="{ty + i * 66}" text-anchor="middle" font-family="{_FONT_STACK}" '
                f'font-weight="700" font-size="54" letter-spacing="-1" fill="{ink}">{esc(line)}</text>'
            )
        my = ty + (len(title_lines) - 1) * 66 + 58
        parts.append(
            f'<text x="{cx}" y="{my}" text-anchor="middle" font-family="{_FONT_STACK}" font-weight="500" '
            f'font-size="28" fill="{muted}" xml:space="preserve">{meta}</text>'
        )
        parts.append(
            f'<text x="{cx}" y="{height - 44}" text-anchor="middle" font-family="{_FONT_STACK}" '
            f'font-weight="600" font-size="22" fill="{faint}">Ranked by the BlogHub community · bloghub.app</text>'
        )
    else:
        left = 72
        parts.append(
            f'<text x="{left}" y="112" font-family="{_FONT_STACK}" font-weight="800" font-size="36" '
            f'letter-spacing="-0.8" fill="{BRAND}">BlogHub</text>'
        )
        pill = _pill(eyebrow, left, 168, 20, accent, "#FFFFFF" if badge.type == "featured" else tint)
        if badge.type == "featured":
            pill = pill.replace('fill="#FFFFFF"/>', 'fill="#FFFFFF" stroke="#E3E5EA" stroke-width="2"/>', 1)
        parts.append(pill)
        title_lines = _wrap(pub.title, 21, 3)
        ty = 296 + (3 - len(title_lines)) * 33  # keep short titles centred in the column
        for i, line in enumerate(title_lines):
            parts.append(
                f'<text x="{left}" y="{ty + i * 66}" font-family="{_FONT_STACK}" font-weight="700" '
                f'font-size="56" letter-spacing="-1.2" fill="{ink}">{esc(line)}</text>'
            )
        my = ty + (len(title_lines) - 1) * 66 + 56
        parts.append(
            f'<text x="{left}" y="{my}" font-family="{_FONT_STACK}" font-weight="500" '
            f'font-size="26" fill="{muted}" xml:space="preserve">{meta}</text>'
        )
        parts.append(
            f'<text x="{left}" y="{height - 52}" font-family="{_FONT_STACK}" font-weight="600" '
            f'font-size="20" fill="{faint}">Ranked by the BlogHub community · bloghub.app</text>'
        )
        parts.append(_medal_panel(badge, 728, 72, 400, 486))

    alt = esc(badge_alt_text(badge))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{alt}">' + "".join(parts) + "</svg>"
    )


@lru_cache(maxsize=128)
def _social_png_cached(badge_id: str, fmt: str, svg: str) -> bytes:
    # Keyed by badge+format too, not just the SVG text.
    return _png_cached.__wrapped__(svg, 1.0)


def render_social_card_png(badge, pub, fmt: str = "landscape") -> bytes:
    return _social_png_cached(str(badge.id), fmt, render_social_card_svg(badge, pub, fmt))


# ── small icons for the award email ───────────────────────────────────────────

_ICON_DIR = Path(__file__).resolve().parent.parent / "assets" / "icons"

ICON_COLORS = {
    "x": "#000000",
    "linkedin": "#0A66C2",
    "facebook": "#1877F2",
    "instagram": "#E4405F",
    "whatsapp": "#25D366",
    "threads": "#000000",
    "bluesky": "#1185FE",
    "reddit": "#FF4500",
    "telegram": "#26A5E4",
    "mail": "#6B7280",
    "image": "#6B7280",
    "landscape": "#6B7280",
    "square": "#6B7280",
    "code": "#6B7280",
    "copy": BRAND,
    "download": BRAND,
}


@lru_cache(maxsize=64)
def render_icon_png(name: str, size: int = 20) -> bytes:
    """A single-colour icon as PNG at 2× (`size` is the display size in px).

    Brand marks are Simple Icons (filled paths); UI glyphs are stroked. Either way the
    colour comes from ICON_COLORS.
    """
    color = ICON_COLORS.get(name, "#6B7280")
    svg = (_ICON_DIR / f"{name}.svg").read_text()
    if "currentColor" in svg:
        svg = svg.replace("currentColor", color)
    else:
        svg = svg.replace("<svg ", f'<svg fill="{color}" ', 1)
    return bytes(
        resvg_py.svg_to_bytes(svg_string=svg, width=size * 2, height=size * 2, skip_system_fonts=True)
    )


def render_medal_png(badge, height: int = 24) -> bytes:
    """Just the badge's emblem, for inline use — e.g. at the start of the award email's
    lead line. Rendered at 2× `height`."""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{EMBLEM_W}" height="{EMBLEM_H}" '
        f'viewBox="0 0 {EMBLEM_W} {EMBLEM_H}">{_emblem_svg(badge)}</svg>'
    )
    return _png_cached(svg, (height * 2) / EMBLEM_H)


def medal_size(height: int = 24) -> tuple[int, int]:
    return round(EMBLEM_W * height / EMBLEM_H), height
