"""Forgiving text search over publications.

A query is turned into a SearchPlan: one group of spellings per meaningful word.
Matching is lenient so ordinary queries find what people mean:

* case, accents and punctuation are ignored ("E-Commerce" == "ecommerce",
  "café" == "cafe", "women's" == "womens"), and words glued together still match
  ("machinelearning" finds "Machine Learning");
* singular and plural forms match each other ("stories" finds "story");
* filler words ("the", "best", "newsletter", "about") are dropped when the query
  has other words, so "best newsletters about AI" searches for "ai";
* very short words ("ai", "ux", "seo") must be whole words, so "ai" no longer
  matches "email" or "maintain";
* a pasted URL ("https://jane.substack.com/p/post") is looked up as its site;
* a word found nowhere in the directory is corrected to the closest real words
  ("newsleter", "pyhton");
* if no publication matches every word, the search falls back to publications
  matching any of them, best matches first (see `resolve_search_plan`).
"""

from __future__ import annotations

import difflib
import re
import time
import unicodedata
from dataclasses import dataclass, field

from sqlalchemy import Text, and_, case, cast, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.helpers.url_normalize import normalize_publication_url

MAX_TERMS = 8
_SHORT_TERM_LEN = 3          # terms this short must match whole words
_TYPO_MIN_LEN = 4            # don't spell-correct shorter terms
_VOCAB_TTL_SECONDS = 600

# Accent folding done in SQL with translate() so no Postgres extension is needed.
_ACCENTED = "áàâäãåāéèêëēíìîïīóòôöõøōúùûüūñçýÿ"
_PLAIN = "aaaaaaaeeeeeiiiiiooooooouuuuuncyy"
assert len(_ACCENTED) == len(_PLAIN)

# Punctuation and spacing ignored when comparing ("compact" form). Only ASCII
# punctuation is listed so letters of any script survive.
_STRIP_CHARS = " \t\r\n-_.,:;!?'\"`~@#$%^&*()+=[]{}|\\/<>"
# Postgres bracket expression for the same set: "]" first and "-" last are
# literal, "[" is kept away from ":", "." and "=", backslash is doubled.
_STRIP_SQL_RE = "[] \t\r\n_.,:;!?'\"`~@#$%^&*()+={}|/<>[\\\\-]+"
_STRIP_PY_RE = re.compile("[" + re.escape(_STRIP_CHARS) + "]+")

# Characters that separate query words ("data_science" is two words). Hyphens, dots, apostrophes and "&" stay
# inside a word ("e-commerce", "node.js", "women's", "r&d") and are then ignored.
_SPLIT_RE = re.compile(r"[\s/,;:!?()\[\]{}|\"<>+=*_]+")
_URLISH_RE = re.compile(r"^(?:https?://|www\.)|^[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:/\S*)?$", re.I)
_SQL_REGEX_SPECIAL = re.compile(r"([.^$*+?()\[\]{}|\\])")

# Dropped when the query has other words.
_STOPWORDS = frozenset(
    "a an and are as at be by for from how i in is it me my of on or our the their "
    "this to what where which who why with you your about into via vs".split()
)
# Words that describe the directory itself rather than a topic. Dropped when the
# query has other words; searched for when they are all there is.
_GENERIC_WORDS = frozenset(
    "best top good great popular new latest favorite favourite recommended "
    "blog blogs blogger bloggers newsletter newsletters publication publications "
    "site sites website websites page pages post posts find search list".split()
)


@dataclass
class SearchTerm:
    text: str                       # the term as typed, lowercased (raw ILIKE fallback)
    variants: list[str]             # compact spellings that count as a match
    short: bool = False             # whole-word match only


@dataclass
class SearchPlan:
    terms: list[SearchTerm]
    phrase: str                     # compact form of the whole meaningful query
    match_all: bool = True          # False = relaxed: any term may match
    corrected: dict[str, list[str]] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.terms)


# ── text helpers (Python side) ───────────────────────────────────────────────

_FOLD_TABLE = str.maketrans(_ACCENTED, _PLAIN)


def fold(text: str) -> str:
    """Lowercase and strip accents (same table as the SQL side, plus Unicode
    decomposition for anything the table doesn't list)."""
    decomposed = unicodedata.normalize("NFKD", text.lower().translate(_FOLD_TABLE))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def compact(text: str) -> str:
    return _STRIP_PY_RE.sub("", fold(text))


def _singular_plural_variants(word: str) -> list[str]:
    """Other spellings to accept. Matching is by substring, so a singular form
    also covers its plural ("newsletter" matches "newsletters")."""
    out = [word]
    if not word.isalpha() or len(word) <= _SHORT_TERM_LEN:
        return out
    singular = word
    if word.endswith("ies") and len(word) > 4:
        singular = word[:-3] + "y"
    elif word.endswith("es") and re.search(r"(s|x|z|ch|sh)es$", word):
        singular = word[:-2]
    elif word.endswith("s") and not re.search(r"(ss|us|is)$", word):
        singular = word[:-1]
    if singular != word:
        out.append(singular)
    # "story" should find "stories": "storie" is a prefix of the plural.
    if singular.endswith("y") and len(singular) > 3 and singular[-2] not in "aeiou":
        out.append(singular[:-1] + "ie")
    return out


def _url_term(token: str) -> str | None:
    """A pasted URL or bare domain becomes its publication's site address."""
    if not _URLISH_RE.search(token):
        return None
    site = normalize_publication_url(token)
    if not site:
        return None
    return re.sub(r"^https?://", "", site)


def _tokenize(search: str) -> list[str]:
    tokens: list[str] = []
    for raw in search.split():
        url = _url_term(raw)
        if url:
            tokens.append(url)
            continue
        for piece in _SPLIT_RE.split(raw):
            piece = piece.strip().lstrip("@#").strip("-.'&")
            if piece:
                tokens.append(piece)
    return tokens


def plan_from_text(search: str | None) -> SearchPlan | None:
    """Build a plan without touching the database (no spelling correction)."""
    if not search or not search.strip():
        return None

    tokens = [(t, compact(t)) for t in _tokenize(search)]
    tokens = [(t, c) for t, c in tokens if c]
    if not tokens:
        return None

    def keep(pred):
        return [(t, c) for t, c in tokens if pred(c)]

    meaningful = keep(lambda c: c not in _STOPWORDS and c not in _GENERIC_WORDS)
    if not meaningful:
        meaningful = keep(lambda c: c not in _STOPWORDS) or tokens
    # Lone letters ("e" from "e commerce") only add noise beside real words.
    if any(len(c) > 1 or c.isdigit() for _, c in meaningful):
        meaningful = [(t, c) for t, c in meaningful if len(c) > 1 or c.isdigit()]

    terms: list[SearchTerm] = []
    seen: set[str] = set()
    for text, comp in meaningful:
        if comp in seen:
            continue
        seen.add(comp)
        short = len(comp) <= _SHORT_TERM_LEN and comp.isascii() and comp.isalnum()
        # Only plain words get plural handling ("node.js" must not become "nodej").
        plain_word = fold(text).replace("'", "").isalpha()
        variants = _singular_plural_variants(comp) if plain_word else [comp]
        terms.append(SearchTerm(text=fold(text), variants=variants, short=short))
        if len(terms) >= MAX_TERMS:
            break

    phrase = "".join(t.variants[0] for t in terms)
    return SearchPlan(terms=terms, phrase=phrase)


# ── vocabulary for spelling correction ───────────────────────────────────────

_vocab_cache: tuple[float, dict[int, list[str]], list[str]] | None = None


async def _vocabulary(db: AsyncSession) -> tuple[dict[int, list[str]], list[str]]:
    """Distinct words used by listed publications and their authors, bucketed by
    length. Cached for a few minutes; the directory changes slowly."""
    global _vocab_cache
    now = time.monotonic()
    if _vocab_cache and now - _vocab_cache[0] < _VOCAB_TTL_SECONDS:
        return _vocab_cache[1], _vocab_cache[2]

    from app.models.publication import Publication
    from app.models.user import User

    rows = await db.execute(
        select(
            Publication.title,
            Publication.description,
            Publication.category,
            cast(Publication.tags, Text),
            User.name,
        )
        .outerjoin(User, User.id == Publication.user_id)
        .where(Publication.is_unlisted.is_(False))
    )
    words: set[str] = set()
    for row in rows.all():
        for value in row:
            if not value:
                continue
            for w in re.split(r"[^\w]+", fold(str(value))):
                if len(w) >= _TYPO_MIN_LEN - 1 and not w.isdigit():
                    words.add(w)

    by_len: dict[int, list[str]] = {}
    for w in words:
        by_len.setdefault(len(w), []).append(w)
    all_words = sorted(words)
    _vocab_cache = (now, by_len, all_words)
    return by_len, all_words


def _closest_words(term: str, by_len: dict[int, list[str]]) -> list[str]:
    candidates: list[str] = []
    for n in range(len(term) - 2, len(term) + 3):
        candidates.extend(by_len.get(n, ()))
    cutoff = 0.8 if len(term) >= 6 else 0.75
    return difflib.get_close_matches(term, candidates, n=3, cutoff=cutoff)


async def _correct_spelling(db: AsyncSession, plan: SearchPlan) -> None:
    """Add the closest real words for any term that appears nowhere."""
    candidates = [
        t for t in plan.terms
        if not t.short and t.variants[0].isalpha() and len(t.variants[0]) >= _TYPO_MIN_LEN
    ]
    if not candidates:
        return
    by_len, all_words = await _vocabulary(db)
    if not all_words:
        return
    joined = "\n".join(all_words)
    for term in candidates:
        if any(v in joined for v in term.variants):
            continue
        fixes = _closest_words(term.variants[0], by_len)
        if fixes:
            plan.corrected[term.text] = fixes
            for fix in fixes:
                for v in _singular_plural_variants(fix):
                    if v not in term.variants:
                        term.variants.append(v)


# ── SQL side ─────────────────────────────────────────────────────────────────

def _sql_fold(col):
    return func.translate(func.lower(func.coalesce(col, "")), _ACCENTED, _PLAIN)


def _sql_compact(col):
    return func.regexp_replace(_sql_fold(col), _STRIP_SQL_RE, "", "g")


def _like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _contains(expr, value: str):
    return expr.like(f"%{_like_escape(value)}%", escape="\\")


def _whole_word(folded_expr, word: str):
    word = _SQL_REGEX_SPECIAL.sub(r"\\\1", word)
    return folded_expr.op("~")(rf"\m{word}s?\M")


def _field_exprs(columns):
    """Folded, compact and raw forms of the given columns, joined with a separator
    that compaction keeps, so words in different fields never run together."""
    sep = literal("\x1f")
    folded = compacted = raw = None
    for col in columns:
        f, c, r = _sql_fold(col), _sql_compact(col), func.coalesce(col, "")
        folded = f if folded is None else folded.concat(sep).concat(f)
        compacted = c if compacted is None else compacted.concat(sep).concat(c)
        raw = r if raw is None else raw.concat(sep).concat(r)
    return folded, compacted, raw


def _term_clause(term: SearchTerm, folded, compacted, raw):
    if term.short:
        return or_(*(_whole_word(folded, v) for v in term.variants))
    clauses = [_contains(compacted, v) for v in term.variants]
    # The term as typed, case-insensitively: keeps scripts that lower() or the
    # compaction above don't handle matching exactly as before.
    clauses.append(raw.ilike(f"%{_like_escape(term.text)}%", escape="\\"))
    return or_(*clauses)


def _publication_fields():
    from app.models.publication import Publication

    return _field_exprs([
        Publication.title,
        Publication.description,
        Publication.category,
        Publication.url,
        cast(Publication.tags, Text),
    ])


def _author_clause(term: SearchTerm):
    from app.models.publication import Publication
    from app.models.user import User

    folded, compacted, raw = _field_exprs([User.name, User.tag])
    return Publication.user_id.in_(select(User.id).where(_term_clause(term, folded, compacted, raw)))


def term_matches(term: SearchTerm):
    folded, compacted, raw = _publication_fields()
    return or_(_term_clause(term, folded, compacted, raw), _author_clause(term))


def search_filter(plan: SearchPlan):
    clauses = [term_matches(t) for t in plan.terms]
    if plan.match_all:
        return and_(*clauses)
    return or_(*clauses)


def search_relevance(plan: SearchPlan):
    """Higher = better. Matching more of the query's words matters most (this is
    what orders the relaxed fallback), then where they matched: whole phrase in
    the title, title words, tags, author, then anywhere."""
    from app.models.publication import Publication

    title = _field_exprs([Publication.title])
    tags = _field_exprs([cast(Publication.tags, Text)])
    site = _field_exprs([Publication.url])
    title_compact = title[1]

    score = literal(0)
    if plan.phrase:
        score = score + case((_contains(title_compact, plan.phrase), 8), else_=0)
        score = score + case(
            (title_compact.like(f"{_like_escape(plan.phrase)}%", escape="\\"), 4), else_=0
        )
    for term in plan.terms:
        score = (
            score
            + case((term_matches(term), 10), else_=0)
            + case((_term_clause(term, *title), 3), else_=0)
            + case((_term_clause(term, *tags), 2), else_=0)
            + case((_term_clause(term, *site), 3), else_=0)
            + case((_author_clause(term), 2), else_=0)
        )
    return score


async def resolve_search_plan(db: AsyncSession, search: str | None, count_strict) -> SearchPlan | None:
    """Build the plan for a query, correcting spelling against the directory and
    relaxing to "any word" when no publication matches every word.

    `count_strict(plan)` returns how many publications match the plan in its
    current (all words) mode under the request's other filters.
    """
    plan = plan_from_text(search)
    if not plan:
        return None
    await _correct_spelling(db, plan)
    if len(plan.terms) > 1 and await count_strict(plan) == 0:
        plan.match_all = False
    return plan
