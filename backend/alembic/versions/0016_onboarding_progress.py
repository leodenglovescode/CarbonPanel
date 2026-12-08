"""Record the completed credentials step of initial setup."""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("onboarding_credentials_saved_at", sa.DateTime()))


def downgrade() -> None:
    op.drop_column("users", "onboarding_credentials_saved_at")
