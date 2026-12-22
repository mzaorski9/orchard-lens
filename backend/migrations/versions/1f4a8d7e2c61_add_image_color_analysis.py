"""Store apple color analysis per image."""

import sqlalchemy as sa
from alembic import op


revision = "1f4a8d7e2c61"
down_revision = "c35f9148a2d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("images", sa.Column("color_counts", sa.JSON()))
    op.add_column("images", sa.Column("color_analysis_token", sa.Uuid()))
    op.add_column("images", sa.Column("color_analysis_queued_at", sa.DateTime(timezone=True)))
    op.add_column("images", sa.Column("color_analysis_error", sa.Text()))


def downgrade() -> None:
    op.drop_column("images", "color_analysis_error")
    op.drop_column("images", "color_analysis_queued_at")
    op.drop_column("images", "color_analysis_token")
    op.drop_column("images", "color_counts")
