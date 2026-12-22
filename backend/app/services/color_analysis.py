from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from app.models.image import Image
from app.services.image_service import batch_image_count_statement


RESERVATION_TIMEOUT = timedelta(minutes=10)


class ColorAnalysisFailedError(Exception):
    """Raised when a candidate photo exhausted its color analysis retries."""


@dataclass(frozen=True, slots=True)
class ColorAnalysisReservation:
    pending: bool
    token: UUID
    image_ids: list[UUID]


def reserve_color_analysis(
    session: Session,
    batch_id: UUID,
    comparisons: dict[str, int],
    *,
    retry_failed: bool,
) -> ColorAnalysisReservation:
    """Claim eligible photos for CLIP and report whether any color estimates are still missing."""
    statement = (
        batch_image_count_statement(batch_id, comparisons)
        .where(
            # dict not calculated yet AND 
            Image.color_counts.is_(None),
            # (apple count is None (not calculated) OR >0; value =0 is skipped (YOLO detected 0 apples))
            or_(Image.detected_apple_count.is_(None), Image.detected_apple_count > 0),
        )
        .order_by(Image.id)
        .with_for_update()
    )
    missing = list(session.scalars(statement))
    if not retry_failed and any(image.color_analysis_error for image in missing):
        raise ColorAnalysisFailedError

    token = uuid4()
    now = datetime.now(timezone.utc)
    image_ids = []
    for image in missing:
        queued_at = image.color_analysis_queued_at
        if queued_at is not None:
            if queued_at.tzinfo is None:
                queued_at = queued_at.replace(tzinfo=timezone.utc)
            if queued_at > now - RESERVATION_TIMEOUT:
                continue

        # if theres no reservation or the processing time has elapsed
        image.color_analysis_token = token
        image.color_analysis_queued_at = now
        image.color_analysis_error = None
        image_ids.append(image.id)
    # if there is no photo to process (missing = []), it results in pending=False and image_id=[]
    return ColorAnalysisReservation(pending=bool(missing), token=token, image_ids=image_ids)


def release_color_reservation(session: Session, token: UUID) -> None:
    """Clear the reservation when a group of color jobs cannot be queued."""
    session.execute(
        update(Image)
        .where(Image.color_analysis_token == token)
        .values(color_analysis_token=None, color_analysis_queued_at=None)
    )
