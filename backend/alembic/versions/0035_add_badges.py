"""add badges table (featured / publication of the day / of the month)

Revision ID: 0035
Revises: 0034
Create Date: 2026-11-26 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0035"
down_revision: Union[str, None] = "0034"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The app's startup `create_all` (app/database.py) may already have created the
    # table from the model if the server ran before this migration. In that case keep
    # it and only add what create_all can't: the indexes below.
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("badges"):
        existing = {ix["name"] for ix in inspector.get_indexes("badges")}
        _create_indexes(existing)
        return

    op.create_table(
        "badges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "publication_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("publications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("category", sa.String(64), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column(
            "featured_slot_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("featured_slots.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("upvote_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("comment_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("email_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("type", "period_start", "category", "rank", name="uq_badge_slot"),
        sa.UniqueConstraint("type", "publication_id", "period_start", name="uq_badge_pub_period"),
        sa.UniqueConstraint("featured_slot_id", name="uq_badge_featured_slot"),
    )
    _create_indexes(set())


def _create_indexes(existing: set[str]) -> None:
    for name, cols in (
        ("ix_badges_publication_id", ["publication_id"]),
        ("ix_badges_user_id", ["user_id"]),
        ("ix_badges_type", ["type"]),
        ("ix_badges_category", ["category"]),
        ("ix_badges_period_start", ["period_start"]),
    ):
        if name not in existing:
            op.create_index(name, "badges", cols)
    # The day badge is unique per day regardless of publication; NULL category means
    # uq_badge_slot can't enforce that on its own.
    if "ix_badges_one_per_day" not in existing:
        op.create_index(
            "ix_badges_one_per_day",
            "badges",
            ["period_start"],
            unique=True,
            postgresql_where=sa.text("type = 'day'"),
        )


def downgrade() -> None:
    op.drop_index("ix_badges_one_per_day", table_name="badges")
    op.drop_index("ix_badges_period_start", table_name="badges")
    op.drop_index("ix_badges_category", table_name="badges")
    op.drop_index("ix_badges_type", table_name="badges")
    op.drop_index("ix_badges_user_id", table_name="badges")
    op.drop_index("ix_badges_publication_id", table_name="badges")
    op.drop_table("badges")
