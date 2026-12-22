from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SqlEnum,
    Float,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.image import Image


class BatchStatus(str, Enum):
    UPLOADING = "uploading"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIALLY_FAILED = "partially_failed"
    FAILED = "failed"


class Batch(Base):
    __tablename__ = "batches"
    __table_args__ = (
        CheckConstraint("total_images >= 0", name="ck_batches_total_images_nonnegative"),
        CheckConstraint(
            "processed_images >= 0",
            name="ck_batches_processed_images_nonnegative",
        ),
        CheckConstraint(
            "failed_images >= 0",
            name="ck_batches_failed_images_nonnegative",
        ),
        CheckConstraint(
            "processed_images + failed_images <= total_images",
            name="ck_batches_progress_not_above_total",
        ),
        CheckConstraint(
            "confidence_threshold >= 0 AND confidence_threshold <= 1",
            name="ck_batches_confidence_threshold_range",
        ),
        CheckConstraint(
            "nms_iou_threshold >= 0 AND nms_iou_threshold <= 1",
            name="ck_batches_nms_iou_threshold_range",
        ),
        CheckConstraint(
            "inference_image_size > 0",
            name="ck_batches_inference_image_size_positive",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    status: Mapped[BatchStatus] = mapped_column(
        SqlEnum(
            BatchStatus,
            name="batch_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda statuses: [status.value for status in statuses],
        ),
        default=BatchStatus.UPLOADING,
        server_default=BatchStatus.UPLOADING.value,
        nullable=False,
        index=True,
    )
    total_images: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    processed_images: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    failed_images: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(
        String(255),
        default="best.pt",
        server_default="best.pt",
        nullable=False,
    )
    confidence_threshold: Mapped[float] = mapped_column(
        Float,
        default=0.27,
        server_default="0.27",
        nullable=False,
    )
    nms_iou_threshold: Mapped[float] = mapped_column(
        Float,
        default=0.7,
        server_default="0.7",
        nullable=False,
    )
    inference_image_size: Mapped[int] = mapped_column(
        Integer,
        default=640,
        server_default="640",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    images: Mapped[list[Image]] = relationship(
        back_populates="batch",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
