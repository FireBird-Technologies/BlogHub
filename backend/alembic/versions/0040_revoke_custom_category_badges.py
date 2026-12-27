"""revoke monthly badges won in user-made (custom) categories (one-time backfill)

Monthly badges now only go to built-in categories. This takes away the ones already
awarded in custom categories. Categories that have since become built-in (Marketing,
Travel, Religion, Food & Cooking, Literature) keep theirs.

Revoked, not deleted, same as `revoke_rank_badges`: the badge is hidden from every
read path and its embed stops resolving, but the row stays.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-27 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: Union[str, None] = "0039"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Snapshot of app.models.publication.CATEGORIES at this revision. Copied rather than
# imported so later changes to the list don't change what this migration did.
BUILTIN_CATEGORIES = [
    "Tech", "Design", "Science", "Business", "Culture", "Health", "Education",
    "Finance", "Entertainment", "Fashion", "Politics", "Philosophy", "Economics",
    "History", "Biology", "Life Sciences", "Physics", "Maths", "Chemistry",
    "Self Improvement", "News", "Marketing", "Travel", "Religion", "Food & Cooking",
    "Literature",
]


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            UPDATE badges
            SET revoked_at = now()
            WHERE type = 'month'
              AND revoked_at IS NULL
              AND category IS NOT NULL
              AND NOT (category = ANY(:builtin))
            """
        ),
        {"builtin": BUILTIN_CATEGORIES},
    )


def downgrade() -> None:
    # Data-only backfill; these revocations can't be told apart from later ones.
    pass
