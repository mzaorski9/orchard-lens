from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.vision_service import COMPARISON_PHOTO_LABELS


class CompareImagesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    image_ids: list[UUID] = Field(
        min_length=2,
        max_length=len(COMPARISON_PHOTO_LABELS),
        description="Image IDs in comparison order: Photo A, Photo B, and optionally Photo C.",
    )
    question: str | None = Field(default=None, min_length=1, max_length=500)

    @field_validator("image_ids")
    @classmethod
    def validate_distinct_image_ids(cls, image_ids: list[UUID]) -> list[UUID]:
        """Reject requests that select the same photo more than once."""
        if len(set(image_ids)) != len(image_ids):
            raise ValueError("Select distinct images.")
        return image_ids


class CompareImagesResponse(BaseModel):
    comparison: str
