from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, computed_field

from app.models.image import ImageStatus


class UploadedImageResponse(BaseModel):
    id: UUID
    original_filename: str


class ImageUploadResponse(BaseModel):
    batch_id: UUID
    accepted_images: list[UploadedImageResponse]
    accepted_count: int


class DetectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    class_id: int
    confidence: float
    x_min: float
    y_min: float
    x_max: float
    y_max: float


class ImageSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    width: int
    height: int
    status: ImageStatus
    detected_apple_count: int | None
    created_at: datetime
    processed_at: datetime | None

    @computed_field
    @property
    def content_url(self) -> str:
        """Build the API URL for fetching this image's original file."""
        return f"/api/images/{self.id}/content"


class BatchImagesResponse(BaseModel):
    batch_id: UUID
    image_count: int
    images: list[ImageSummaryResponse]


class ImageDetailResponse(ImageSummaryResponse):
    detections: list[DetectionResponse]
