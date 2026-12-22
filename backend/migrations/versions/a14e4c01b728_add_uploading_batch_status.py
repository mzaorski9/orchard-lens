"""add uploading batch status

Revision ID: a14e4c01b728
Revises: ce06299f688f
Create Date: 2026-11-15

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a14e4c01b728"
down_revision: str | Sequence[str] | None = "ce06299f688f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


OLD_STATUSES = (
    "queued",
    "processing",
    "completed",
    "partially_failed",
    "failed",
)

NEW_STATUSES = (
    "uploading",
    *OLD_STATUSES,
)


def upgrade() -> None:
    op.drop_constraint("batch_status", "batches", type_="check")
    op.create_check_constraint(
        "batch_status",
        "batches",
        sa.column("status").in_(NEW_STATUSES),
    )
    op.alter_column("batches", "status", server_default="uploading")


def downgrade() -> None:
    op.execute(
        sa.text("UPDATE batches SET status = 'queued' WHERE status = 'uploading'")
    )
    op.drop_constraint("batch_status", "batches", type_="check")
    op.create_check_constraint(
        "batch_status",
        "batches",
        sa.column("status").in_(OLD_STATUSES),
    )
    op.alter_column("batches", "status", server_default="queued")
