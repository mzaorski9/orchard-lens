from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.schemas.image import ImageSummaryResponse

class ColorFilter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    color: Literal["green", "red", "yellow"]
    amount: Literal["present", "mostly", "almost_all", "all"]


class ColorPercentageFilter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    color: Literal["green", "red", "yellow"]
    comparison: Literal["eq", "gte", "gt", "lte", "lt"]
    percentage: float = Field(ge=0, le=100)


ColorCondition = ColorFilter | ColorPercentageFilter


class ParseSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str = Field(min_length=1, max_length=500)


class ParsedSearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    apple_count_gt: int | None = Field(
        ge=0,
        description="Exclusive lower bound on detected apples per photo.",
    )
    apple_count_gte: int | None = Field(
        ge=0,
        description="Inclusive lower bound on detected apples per photo.",
    )
    apple_count_lt: int | None = Field(
        ge=0,
        description="Exclusive upper bound on detected apples per photo.",
    )
    apple_count_lte: int | None = Field(
        ge=0,
        description="Inclusive upper bound on detected apples per photo.",
    )
    apple_count_eq: int | None = Field(
        ge=0,
        description="Exact detected apple count.",
    )
    apple_count_ne: int | None = Field(
        ge=0,
        description="A detected apple count to exclude.",
    )
    color_filters: list[ColorCondition]
    unsupported_constraints: list[str]

    @computed_field
    @property
    def color_filter(self) -> ColorFilter | None:
        """Expose the original response field when there is one qualitative color filter."""
        if len(self.color_filters) == 1 and isinstance(self.color_filters[0], ColorFilter):
            return self.color_filters[0]
        return None

    def count_filters(self) -> dict[str, int]:
        """Collect the count operators and values present in the parsed search."""
        comparisons = {
            "gt": self.apple_count_gt,
            "gte": self.apple_count_gte,
            "lt": self.apple_count_lt,
            "lte": self.apple_count_lte,
            "eq": self.apple_count_eq,
            "ne": self.apple_count_ne,
        }
        return {operator: count for operator, count in comparisons.items() if count is not None}

    @model_validator(mode="after")
    def validate_comparisons(self) -> Self:
        """Check that the requested apple count comparisons can be combined."""
        comparisons = self.count_filters()
        if "gt" in comparisons and "gte" in comparisons:
            raise ValueError("Set at most one apple-count lower bound.")
        if "lt" in comparisons and "lte" in comparisons:
            raise ValueError("Set at most one apple-count upper bound.")
        if len(comparisons) > 1 and ("eq" in comparisons or "ne" in comparisons):
            raise ValueError("An exact or excluded apple count must be the only comparison.")
        return self


class BatchSearchResponse(ParsedSearchQuery):
    batch_id: UUID
    color_analysis_pending: bool = False
    image_count: int | None = Field(
        description="Number of matches, or null while color analysis is pending or the search is unsupported.",
    )
    images: list[ImageSummaryResponse]



