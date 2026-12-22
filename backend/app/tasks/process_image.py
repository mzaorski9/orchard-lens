from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from celery import Task
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionFactory
from app.models.batch import Batch, BatchStatus
from app.models.detection import Detection
from app.models.image import Image, ImageStatus
from app.services.detector import ImagePrediction, get_detector
from app.services.storage import get_image_storage
from app.worker.celery_app import celery_app


@dataclass(frozen=True, slots=True)
class ProcessingContext:
    image_id: UUID
    batch_id: UUID
    storage_key: str
    confidence_threshold: float
    nms_iou_threshold: float
    inference_image_size: int


def _claim_image(session: Session, image_id: UUID) -> ProcessingContext | None:
    """Mark a queued image as processing and collect the settings needed for inference."""
    image = session.scalar(
        select(Image).where(Image.id == image_id).with_for_update()
    ) # SELECT ... FOR UPDATE; row lock mechanism

    if image is None or image.status != ImageStatus.QUEUED:
        return None

    batch = session.get(Batch, image.batch_id)

    if batch is None:
        return None

    image.status = ImageStatus.PROCESSING
    image.processing_started_at = datetime.now(timezone.utc)
    image.error_message = None

    if batch.status == BatchStatus.QUEUED:
        batch.status = BatchStatus.PROCESSING

    context = ProcessingContext(
        image_id=image.id,
        batch_id=batch.id,
        storage_key=image.storage_key,
        confidence_threshold=batch.confidence_threshold,
        nms_iou_threshold=batch.nms_iou_threshold,
        inference_image_size=batch.inference_image_size,
    )

    session.commit()
    return context


def _update_batch_progress(session: Session, batch_id: UUID) -> None:
    """Recount completed and failed images and set the batch status."""
    batch = session.scalar(
        select(Batch).where(Batch.id == batch_id).with_for_update()
    )

    if batch is None:
        return

    completed_count = session.scalar(
        select(func.count(Image.id)).where(
            Image.batch_id == batch_id,
            Image.status == ImageStatus.COMPLETED,
        ) 
    ) or 0
    failed_count = session.scalar(
        select(func.count(Image.id)).where(
            Image.batch_id == batch_id,
            Image.status == ImageStatus.FAILED,
        )
    ) or 0

    batch.processed_images = completed_count
    batch.failed_images = failed_count

    if completed_count + failed_count < batch.total_images:
        batch.status = BatchStatus.PROCESSING
        return

    batch.completed_at = datetime.now(timezone.utc)

    if failed_count == batch.total_images:
        batch.status = BatchStatus.FAILED
    elif failed_count > 0:
        batch.status = BatchStatus.PARTIALLY_FAILED
    else:
        batch.status = BatchStatus.COMPLETED


def _store_prediction(
    session: Session,
    context: ProcessingContext,
    prediction: ImagePrediction,
) -> None:
    """Save the new boxes and apple count, then update the batch progress."""
    image = session.scalar(
        select(Image).where(Image.id == context.image_id).with_for_update()
    )

    if image is None:
        return

    # delete detections from the image before applying new ones
    session.execute(delete(Detection).where(Detection.image_id == image.id))

    session.add_all(
        [
            Detection(
                image_id=image.id,
                class_id=detection.class_id,
                confidence=detection.confidence,
                x_min=detection.x_min,
                y_min=detection.y_min,
                x_max=detection.x_max,
                y_max=detection.y_max,
            )
            for detection in prediction.detections  # every rectangle from the image
        ]
    )

    image.detected_apple_count = prediction.apple_count
    image.color_counts = None
    image.color_analysis_token = None
    image.color_analysis_queued_at = None
    image.color_analysis_error = None
    image.status = ImageStatus.COMPLETED
    image.processed_at = datetime.now(timezone.utc)
    image.error_message = None

    _update_batch_progress(session, context.batch_id)
    session.commit()


def _reset_for_retry(
    session: Session,
    context: ProcessingContext,
    error: Exception,
) -> None:
    """Put an image back in the queue after an error that can be retried."""
    image = session.get(Image, context.image_id)

    if image is None:
        return

    image.status = ImageStatus.QUEUED
    image.error_message = str(error)[:4000]
    session.commit()


def _store_failure(
    session: Session,
    context: ProcessingContext,
    error: Exception,
) -> None:
    """Save the final error for an image and update the batch progress."""
    image = session.scalar(
        select(Image).where(Image.id == context.image_id).with_for_update()
    )

    if image is None:
        return

    image.status = ImageStatus.FAILED
    image.processed_at = datetime.now(timezone.utc)
    image.error_message = str(error)[:4000]

    _update_batch_progress(session, context.batch_id)
    session.commit()


@celery_app.task(
    bind=True,
    max_retries=2,
    name="orchard_lens.process_image",
)
def process_image(self: Task, image_id: str) -> dict[str, str | int]:
    # NOTE:
    # 1. Open session
    # Claim image
    # Commit and close session

    # 2. Run expensive YOLO inference 
    # (no session open during interference - because its long task)
    # No database session held

    # 3. Open another session
    # Store detections or failure
    # Update batch progress
    # Commit and close session

    """Process one queued image with YOLO and retry or record any failure."""
    parsed_image_id = UUID(image_id)

    with SessionFactory() as session:
        context = _claim_image(session, parsed_image_id)

    if context is None:
        return {"image_id": image_id, "status": "skipped"}

    try:
        settings = get_settings()
        image_path = get_image_storage().resolve(context.storage_key)
        detector = get_detector(
            model_path=settings.model_path,
            confidence_threshold=context.confidence_threshold,
            nms_iou_threshold=context.nms_iou_threshold,
            image_size=context.inference_image_size,
        )
        prediction = detector.predict(image_path)

        with SessionFactory() as session:
            _store_prediction(session, context, prediction)

        return {
            "image_id": image_id,
            "status": "completed",
            "detected_apple_count": prediction.apple_count,
        }
    except Exception as error:
        if self.request.retries < self.max_retries:
            with SessionFactory() as session:
                _reset_for_retry(session, context, error)

            raise self.retry(
                exc=error,
                countdown=2 ** (self.request.retries + 1),
            )

        with SessionFactory() as session:
            _store_failure(session, context, error)

        raise
