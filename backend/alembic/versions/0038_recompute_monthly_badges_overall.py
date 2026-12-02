"""recompute monthly badges by overall standing (one-time backfill)

Monthly "Top in {category}" badges used to go to the top 3 publications *submitted*
in that month. The rule is now overall standing: every non-unlisted publication in
the category, scored by upvotes + comments as they stood when the month ended
(upvotes = stored upvote_count minus upvotes recorded since) (see
`top_overall_for_category` in app/helpers/badges.py — keep the two in sync).
Resubmits no longer revoke monthly badges.

For Oct and Nov 2026 (always, even if never awarded) and every other month that
already has monthly badges:
1. rank the top 3 per category under the new rule;
2. delete that month's rows (revoked or not) that don't match a new (pub, category, rank);
3. keep matching rows (same id, so embeds keep working), un-revoke them and refresh
   their counts and owner;
4. insert the missing winners silently (email_sent_at = now(), no award email).

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-02 00:00:00.000000

"""
from datetime import date
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: Union[str, None] = "0037"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ALWAYS_MONTHS = (date(2026, 10, 1), date(2026, 11, 1))

_RANKED = """
    WITH up AS (  -- upvotes recorded since the month ended
        SELECT publication_id, count(*) AS cnt FROM upvotes
        WHERE created_at >= :as_of GROUP BY publication_id
    ),
    cc AS (
        SELECT publication_id, count(*) AS cnt FROM comments
        WHERE created_at < :as_of GROUP BY publication_id
    ),
    scored AS (
        SELECT p.id, p.user_id, p.category, p.created_at,
               greatest(p.upvote_count - coalesce(up.cnt, 0), 0) AS upvotes,
               coalesce(cc.cnt, 0) AS comments
        FROM publications p
        LEFT JOIN up ON up.publication_id = p.id
        LEFT JOIN cc ON cc.publication_id = p.id
        WHERE p.is_unlisted IS FALSE
    ),
    ranked AS (
        SELECT *, row_number() OVER (
            PARTITION BY category
            ORDER BY upvotes + comments DESC, created_at DESC, id DESC
        ) AS rank
        FROM scored
        WHERE created_at < :as_of OR upvotes + comments > 0
    ),
    winners AS (SELECT * FROM ranked WHERE rank <= 3)
"""


def upgrade() -> None:
    bind = op.get_bind()
    months = {
        r[0]
        for r in bind.execute(
            sa.text("SELECT DISTINCT period_start FROM badges WHERE type = 'month'")
        )
    }
    # Always (re)compute Oct and Nov 2026, even where they were never awarded.
    months |= set(ALWAYS_MONTHS)
    for month_start in sorted(months):
        params = {"month_start": month_start}
        as_of, period_end = bind.execute(
            sa.text(
                "SELECT (CAST(:month_start AS date) + interval '1 month') AT TIME ZONE 'UTC', "
                "CAST(CAST(:month_start AS date) + interval '1 month' AS date) - 1"
            ),
            params,
        ).one()
        params.update(as_of=as_of, period_end=period_end)

        # 2. drop rows that aren't a winner in that exact slot
        bind.execute(
            sa.text(
                _RANKED
                + """
                DELETE FROM badges b
                WHERE b.type = 'month' AND b.period_start = :month_start
                  AND NOT EXISTS (
                      SELECT 1 FROM winners w
                      WHERE w.id = b.publication_id AND w.category = b.category AND w.rank = b.rank
                  )
                """
            ),
            params,
        )
        # 3. keep and refresh rows that still win their slot
        bind.execute(
            sa.text(
                _RANKED
                + """
                UPDATE badges b
                SET revoked_at = NULL, user_id = w.user_id,
                    upvote_count = w.upvotes, comment_count = w.comments,
                    period_end = :period_end
                FROM winners w
                WHERE b.type = 'month' AND b.period_start = :month_start
                  AND w.id = b.publication_id AND w.category = b.category AND w.rank = b.rank
                """
            ),
            params,
        )
        # 4. add the missing winners, silently
        bind.execute(
            sa.text(
                _RANKED
                + """
                INSERT INTO badges (id, publication_id, user_id, type, rank, category,
                                    period_start, period_end, upvote_count, comment_count,
                                    created_at, email_sent_at)
                SELECT gen_random_uuid(), w.id, w.user_id, 'month', w.rank, w.category,
                       :month_start, :period_end, w.upvotes, w.comments, now(), now()
                FROM winners w
                WHERE NOT EXISTS (
                    SELECT 1 FROM badges b
                    WHERE b.type = 'month' AND b.period_start = :month_start
                      AND b.publication_id = w.id AND b.category = w.category AND b.rank = w.rank
                )
                """
            ),
            params,
        )


def downgrade() -> None:
    # Data-only backfill; the old submission-month awards aren't kept.
    pass
