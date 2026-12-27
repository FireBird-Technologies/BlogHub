"""add featured_intents (follow up with users who open the feature modal but don't book)

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-27 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039"
down_revision: Union[str, None] = "0038"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Startup `create_all` may already have created the table from the model.
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("featured_intents"):
        return
    op.create_table(
        "featured_intents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("checkout_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("followed_up_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("nudge_sent", sa.Boolean(), nullable=True),
        sa.Column("admin_notified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_featured_intents_user_id", "featured_intents", ["user_id"], unique=True)
    op.create_index("ix_featured_intents_opened_at", "featured_intents", ["opened_at"])
    op.create_index("ix_featured_intents_followed_up_at", "featured_intents", ["followed_up_at"])


def downgrade() -> None:
    op.drop_index("ix_featured_intents_followed_up_at", table_name="featured_intents")
    op.drop_index("ix_featured_intents_opened_at", table_name="featured_intents")
    op.drop_index("ix_featured_intents_user_id", table_name="featured_intents")
    op.drop_table("featured_intents")
