from pathlib import Path
from uuid import UUID, uuid4

from fastapi import UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.batch import Batch, BatchStatus
from app.models.image import Image, ImageStatus
from app.services.storage import LocalImageStorage


class BatchServiceError(Exception):
    """Base error for invalid batch operations."""


class BatchNotFoundError(BatchServiceError):
    """Raised when a requested batch does not exist."""


class BatchNotUploadingError(BatchServiceError):
    """Raised when uploads are attempted after a batch is finalized."""


class EmptyBatchError(BatchServiceError):
    """Raised when an empty batch is finalized."""


class EmptyUploadError(BatchServiceError):
    """Raised when an upload request contains no files."""


class BatchImageLimitError(BatchServiceError):
    """Raised when a batch would exceed its configured image limit."""


def create_batch(
    session: Session,
    model_name: str = "best.pt",
    confidence_threshold: float = 0.25,
    nms_iou_threshold: float = 0.7,
    inference_image_size: int = 640,
    *,
    batch_id: UUID | None = None,
) -> Batch:
    """Save a new uploading batch with the inference settings its jobs will use."""
    batch = Batch(
        id=batch_id,
        status=BatchStatus.UPLOADING,
        model_name=model_name,
        confidence_threshold=confidence_threshold,
        nms_iou_threshold=nms_iou_threshold,
        inference_image_size=inference_image_size,
    )

    try:
        session.add(batch)
        session.commit()
        session.refresh(batch)
    except Exception:       
        session.rollback()
        raise

    return batch


def get_batch(session: Session, batch_id: UUID) -> Batch:
    """Fetch a batch by ID or raise an error if it is missing."""
    batch = session.get(Batch, batch_id)

    if batch is None:
        raise BatchNotFoundError(f"Batch {batch_id} was not found.")

    return batch


def _get_batch_for_update(session: Session, batch_id: UUID) -> Batch:
    """Lock the batch row while its upload or processing state changes."""
    batch = session.scalar(
        select(Batch).where(Batch.id == batch_id).with_for_update()
    )

    if batch is None:
        raise BatchNotFoundError(f"Batch {batch_id} was not found.")

    return batch


def add_images(
    session: Session,
    batch_id: UUID,
    uploads: list[UploadFile],
    storage: LocalImageStorage,
    max_batch_images: int,
) -> list[Image]:
    """Validate and store the uploaded files, then create their image records."""
    batch = _get_batch_for_update(session, batch_id)

    if batch.status != BatchStatus.UPLOADING:
        raise BatchNotUploadingError(
            f"Batch {batch_id} no longer accepts image uploads."
        )

    if not uploads:
        raise EmptyUploadError("At least one image is required.")

    current_count = session.scalar(
        select(func.count(Image.id)).where(Image.batch_id == batch_id)
    ) or 0

    if current_count + len(uploads) > max_batch_images:
        raise BatchImageLimitError(
            f"A batch may contain at most {max_batch_images} images."
        )

    created_images: list[Image] = []
    saved_storage_keys: list[str] = []

    try:
        for upload in uploads:
            image_id = uuid4()
            stored = storage.save(batch_id, image_id, upload)
            saved_storage_keys.append(stored.storage_key)

            original_filename = Path(upload.filename or "image").name.strip() or "image"

            image = Image(
                id=image_id,
                batch_id=batch_id,
                original_filename=original_filename[:255],
                storage_key=stored.storage_key,
                content_type=stored.content_type,
                size_bytes=stored.size_bytes,
                width=stored.width,
                height=stored.height,
                status=ImageStatus.UPLOADED,
            )
            session.add(image)
            created_images.append(image)

        session.commit()

        for image in created_images:
            session.refresh(image)
    except Exception:
        session.rollback()

        for storage_key in saved_storage_keys:
            storage.delete(storage_key)

        raise

    return created_images


def complete_batch(session: Session, batch_id: UUID) -> Batch:
    """Finalize uploads and mark the batch and images as queued for processing."""
    batch = _get_batch_for_update(session, batch_id)

    if batch.status == BatchStatus.QUEUED:
        return batch

    if batch.status != BatchStatus.UPLOADING:
        raise BatchNotUploadingError(
            f"Batch {batch_id} has already been finalized."
        )

    image_count = session.scalar(
        select(func.count(Image.id)).where(Image.batch_id == batch_id)
    ) or 0

    if image_count == 0:
        raise EmptyBatchError("An empty batch cannot be completed.")

    try:
        session.execute(
            update(Image)
            .where(Image.batch_id == batch_id)
            .values(status=ImageStatus.QUEUED)
        )
        batch.total_images = image_count
        batch.status = BatchStatus.QUEUED
        session.commit()
        session.refresh(batch)
    except Exception:
        session.rollback()
        raise

    return batch


def get_queued_image_ids(session: Session, batch_id: UUID) -> list[UUID]:
    """List the IDs of images in the batch that are ready for a worker."""
    return list(
        session.scalars(
            select(Image.id).where(
                Image.batch_id == batch_id,
                Image.status == ImageStatus.QUEUED,
            )
        )
    )
