from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.batch import BatchStatus


class BatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: BatchStatus
    total_images: int
    processed_images: int
    failed_images: int
    model_name: str
    confidence_threshold: float
    nms_iou_threshold: float
    inference_image_size: int
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
