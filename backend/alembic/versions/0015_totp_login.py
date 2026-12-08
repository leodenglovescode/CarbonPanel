"""Persist TOTP login attempts and replay protection."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("totp_challenge", sa.String(), nullable=True))
    op.add_column("users", sa.Column("totp_failed_window", sa.Integer(), nullable=True))
    op.add_column(
        "users", sa.Column("totp_failures", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("users", sa.Column("totp_last_step", sa.Integer(), nullable=True))


def downgrade() -> None:
    for column in ("totp_last_step", "totp_failures", "totp_failed_window", "totp_challenge"):
        op.drop_column("users", column)
