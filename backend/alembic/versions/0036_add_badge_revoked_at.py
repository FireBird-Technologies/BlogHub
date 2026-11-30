"""add badges.revoked_at (day/month badges revoked when a publication is resubmitted)

Revision ID: 0036
Revises: 0035
Create Date: 2026-11-30 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: Union[str, None] = "0035"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Startup `create_all` may already have created the table with this column.
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("badges")}
    if "revoked_at" not in columns:
        op.add_column("badges", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("badges", "revoked_at")
