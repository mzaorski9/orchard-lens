from uuid import UUID

from celery import Task
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.database import SessionFactory
from app.models.image import Image, ImageStatus
from app.services.color_detector import classify_apple_colors
from app.services.storage import get_image_storage
from app.worker.celery_app import celery_app


@celery_app.task(bind=True, max_retries=2, name="orchard_lens.process_image_colors")
def process_image_colors(self: Task, image_id: str, reservation_token: str) -> None:
    """Classify one reserved photo and save its color counts if the reservation is still valid."""
    claim = (
        Image.id == UUID(image_id),
        Image.status == ImageStatus.COMPLETED,
        Image.color_analysis_token == UUID(reservation_token),
        Image.color_counts.is_(None),
    )
    try:
        with SessionFactory() as session:
            image = session.scalar(select(Image).where(*claim).options(selectinload(Image.detections)))
            if image is None:
                return
            storage_key, detections = image.storage_key, list(image.detections)

        path = get_image_storage().resolve(storage_key)

        # clip detection 
        counts = classify_apple_colors(path, detections) # {color : count}
        
        with SessionFactory.begin() as session:
            session.execute(
                update(Image).where(*claim).values(
                    color_counts=counts,
                    color_analysis_token=None,
                    color_analysis_queued_at=None,
                    color_analysis_error=None,
                )
            )
    except Exception as error:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=error, countdown=2 ** (self.request.retries + 1))

        with SessionFactory.begin() as session:
            session.execute(
                update(Image).where(*claim).values(
                    color_analysis_token=None,
                    color_analysis_queued_at=None,
                    color_analysis_error=str(error)[:4000] or type(error).__name__,
                )
            )
        raise

