from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.image import Image


class Detection(Base):
    __tablename__ = "detections"
    __table_args__ = (
        CheckConstraint("class_id >= 0", name="ck_detections_class_id_nonnegative"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_detections_confidence_range",
        ),
        CheckConstraint(
            "x_min >= 0 AND x_min <= 1 AND x_max >= 0 AND x_max <= 1",
            name="ck_detections_x_coordinates_range",
        ),
        CheckConstraint(
            "y_min >= 0 AND y_min <= 1 AND y_max >= 0 AND y_max <= 1",
            name="ck_detections_y_coordinates_range",
        ),
        CheckConstraint("x_max > x_min", name="ck_detections_x_order"),
        CheckConstraint("y_max > y_min", name="ck_detections_y_order"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    image_id: Mapped[UUID] = mapped_column(
        ForeignKey("images.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    class_id: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    x_min: Mapped[float] = mapped_column(Float, nullable=False)
    y_min: Mapped[float] = mapped_column(Float, nullable=False)
    x_max: Mapped[float] = mapped_column(Float, nullable=False)
    y_max: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    image: Mapped[Image] = relationship(back_populates="detections")
