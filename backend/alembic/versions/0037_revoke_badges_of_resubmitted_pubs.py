"""revoke day/month badges of publications resubmitted after winning (one-time backfill)

Before 0036, resubmitting a publication reset its created_at but kept its badges, so
a resubmitted past winner showed as "submitted today" with old awards. A genuine
day/month winner was always submitted inside its award period, so any day/month badge
whose publication's created_at (UTC date) is after the period's end belongs to a
publication that was resubmitted since. Revoke those, same as `revoke_rank_badges`
now does at resubmit time. The rows stay, so the slots are not re-awarded.

Revision ID: 0037
Revises: 0036
Create Date: 2026-11-30 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0037"
down_revision: Union[str, None] = "0036"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE badges AS b
        SET revoked_at = now()
        FROM publications AS p
        WHERE p.id = b.publication_id
          AND b.type IN ('day', 'month')
          AND b.revoked_at IS NULL
          AND (p.created_at AT TIME ZONE 'UTC')::date > b.period_end
        """
    )


def downgrade() -> None:
    # Data-only backfill; revocations can't be told apart from later ones.
    pass
