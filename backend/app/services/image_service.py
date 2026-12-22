from decimal import Decimal
from operator import eq, ge, gt, le, lt, ne
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.models.image import Image, ImageStatus
from app.schemas.search import ColorCondition, ColorFilter
from app.services.batch_service import get_batch


COUNT_OPERATORS = {"gt": gt, "gte": ge, "lt": lt, "lte": le, "eq": eq, "ne": ne}


class ImageNotFoundError(Exception):
    """Raised when an image record does not exist."""


def list_batch_images(session: Session, batch_id: UUID) -> list[Image]:
    """Return the image records that belong to a batch."""
    get_batch(session, batch_id)

    return list(
        session.scalars(
            select(Image)
            .where(Image.batch_id == batch_id)
            .order_by(Image.created_at, Image.id)
        )
    )


def batch_image_count_statement(
    batch_id: UUID,
    comparisons: dict[str, int],
) -> Select[tuple[Image]]:
    """Build a query for completed batch photos that match the count filters."""
    statement = select(Image).where(
        Image.batch_id == batch_id,
        Image.status == ImageStatus.COMPLETED,
    )
    # filter images that meet comparison condition (gt, lt, eq, etc)
    for operator, count in comparisons.items():
        statement = statement.where(COUNT_OPERATORS[operator](Image.detected_apple_count, count))

    return statement


def search_batch_images_by_count(
    session: Session,
    batch_id: UUID,
    comparisons: dict[str, int],
    color_filters: list[ColorCondition] | None = None,
) -> list[Image]:

    # fetch all images that meet concrete comparison: gt, lt, eq, etc
    """Fetch completed batch photos that match the requested count and color filters."""
    statement = batch_image_count_statement(batch_id, comparisons)

    if color_filters:
        # { 'color': <SQL query about ['color'] count> }
        counts = {color: Image.color_counts[color].as_integer() for color in ("green", "red", "yellow")}
        total = sum(counts.values())
        statement = statement.where(total > 0)
        for condition in color_filters:
            count = counts[condition.color]
            if isinstance(condition, ColorFilter):
                predicate = {
                    "present": count > 0,
                    "mostly": count * 2 > total,
                    "almost_all": count * 10 >= total * 9,
                    "all": count == total,
                }[condition.amount]
            else:
                percentage = Decimal(str(condition.percentage))
                predicate = COUNT_OPERATORS[condition.comparison](count * 100, percentage * total)
            statement = statement.where(predicate)

    return list(session.scalars(statement.order_by(Image.created_at, Image.id)))



def get_image(session: Session, image_id: UUID) -> Image:
    """Fetch an image by ID or raise an error if it is missing."""
    image = session.get(Image, image_id)

    if image is None:
        raise ImageNotFoundError(f"Image {image_id} was not found.")

    return image


def get_image_with_detections(session: Session, image_id: UUID) -> Image:
    """Fetch an image and load its saved detection boxes."""
    image = session.scalar(
        select(Image)
        .where(Image.id == image_id)
        .options(selectinload(Image.detections)) # load detections relationship 
    )

    if image is None:
        raise ImageNotFoundError(f"Image {image_id} was not found.")

    return image


