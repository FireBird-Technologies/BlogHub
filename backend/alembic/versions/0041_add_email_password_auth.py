"""add built-in email + password sign-in

- users.auth_provider: which provider owns the account ("google" or "email").
  Every existing row is a Google account, hence the server default.
- users.password_hash: Argon2id hash, set only for email accounts.
- users.google_id becomes nullable: an email account has no Google subject id.
  The unique index stays, and Postgres allows many NULLs under it.
- email_verification_codes: the one-time codes for signup and password reset.
  A pending signup lives here, not in users, so a row in users is always a
  verified account.

Revision ID: 0041
Revises: 0040
Create Date: 2027-01-01 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: Union[str, None] = "0040"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("auth_provider", sa.String(length=16), nullable=False, server_default="google"),
    )
    op.add_column("users", sa.Column("password_hash", sa.Text(), nullable=True))
    op.alter_column("users", "google_id", existing_type=sa.String(length=128), nullable=True)

    op.create_table(
        "email_verification_codes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("pending_password_hash", sa.Text(), nullable=True),
        sa.Column("pending_name", sa.String(length=256), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_email_verification_codes_email_purpose",
        "email_verification_codes",
        ["email", "purpose"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_email_verification_codes_email_purpose", table_name="email_verification_codes"
    )
    op.drop_table("email_verification_codes")
    # Email accounts have no google_id, so they have to go before the column can be
    # NOT NULL again.
    op.execute("DELETE FROM users WHERE google_id IS NULL")
    op.alter_column("users", "google_id", existing_type=sa.String(length=128), nullable=False)
    op.drop_column("users", "password_hash")
    op.drop_column("users", "auth_provider")
