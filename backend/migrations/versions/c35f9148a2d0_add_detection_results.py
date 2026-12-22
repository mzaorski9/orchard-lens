"""add detection results

Revision ID: c35f9148a2d0
Revises: a14e4c01b728
Create Date: 2026-11-18

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "c35f9148a2d0"
down_revision: str | Sequence[str] | None = "a14e4c01b728"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add inference settings to batches and create the detections table."""
    op.add_column(
        "batches",
        sa.Column("model_name", sa.String(length=255), server_default="best.pt", nullable=False),
    )
    op.add_column(
        "batches",
        sa.Column("confidence_threshold", sa.Float(), server_default="0.25", nullable=False),
    )
    op.add_column(
        "batches",
        sa.Column("nms_iou_threshold", sa.Float(), server_default="0.7", nullable=False),
    )
    op.add_column(
        "batches",
        sa.Column("inference_image_size", sa.Integer(), server_default="640", nullable=False),
    )
    op.create_check_constraint(
        "ck_batches_confidence_threshold_range",
        "batches",
        "confidence_threshold >= 0 AND confidence_threshold <= 1",
    )
    op.create_check_constraint(
        "ck_batches_nms_iou_threshold_range",
        "batches",
        "nms_iou_threshold >= 0 AND nms_iou_threshold <= 1",
    )
    op.create_check_constraint(
        "ck_batches_inference_image_size_positive",
        "batches",
        "inference_image_size > 0",
    )

    op.create_table(
        "detections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("image_id", sa.Uuid(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("x_min", sa.Float(), nullable=False),
        sa.Column("y_min", sa.Float(), nullable=False),
        sa.Column("x_max", sa.Float(), nullable=False),
        sa.Column("y_max", sa.Float(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("class_id >= 0", name="ck_detections_class_id_nonnegative"),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_detections_confidence_range",
        ),
        sa.CheckConstraint(
            "x_min >= 0 AND x_min <= 1 AND x_max >= 0 AND x_max <= 1",
            name="ck_detections_x_coordinates_range",
        ),
        sa.CheckConstraint(
            "y_min >= 0 AND y_min <= 1 AND y_max >= 0 AND y_max <= 1",
            name="ck_detections_y_coordinates_range",
        ),
        sa.CheckConstraint("x_max > x_min", name="ck_detections_x_order"),
        sa.CheckConstraint("y_max > y_min", name="ck_detections_y_order"),
        sa.ForeignKeyConstraint(["image_id"], ["images.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_detections_image_id"),
        "detections",
        ["image_id"],
        unique=False,
    )


def downgrade() -> None:
    """Remove the detections table and the batch inference settings."""
    op.drop_index(op.f("ix_detections_image_id"), table_name="detections")
    op.drop_table("detections")

    op.drop_constraint(
        "ck_batches_inference_image_size_positive",
        "batches",
        type_="check",
    )
    op.drop_constraint(
        "ck_batches_nms_iou_threshold_range",
        "batches",
        type_="check",
    )
    op.drop_constraint(
        "ck_batches_confidence_threshold_range",
        "batches",
        type_="check",
    )
    op.drop_column("batches", "inference_image_size")
    op.drop_column("batches", "nms_iou_threshold")
    op.drop_column("batches", "confidence_threshold")
    op.drop_column("batches", "model_name")
