from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from kombu.exceptions import OperationalError as BrokerOperationalError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_database_session
from app.models.image import ImageStatus
from app.schemas.batch import BatchResponse
from app.schemas.comparison import CompareImagesRequest, CompareImagesResponse
from app.schemas.image import ImageUploadResponse, UploadedImageResponse
from app.services.batch_service import (
    BatchImageLimitError,
    BatchNotFoundError,
    BatchNotUploadingError,
    EmptyBatchError,
    EmptyUploadError,
    add_images,
    complete_batch,
    create_batch,
    get_batch,
    get_queued_image_ids,
)
from app.services.image_service import ImageNotFoundError, get_image
from app.services.storage import (
    EmptyImageError,
    ImageStorageError,
    ImageTooLargeError,
    InvalidImageError,
    LocalImageStorage,
    UnsupportedImageFormatError,
    get_image_storage,
)
from app.services.task_dispatcher import enqueue_image_tasks
from app.services.vision_service import (
    DEFAULT_COMPARISON_QUESTION,
    ComparisonPhoto,
    VisionImageError,
    VisionNotConfiguredError,
    VisionProviderError,
    compare_photos,
)
from app.demo import DEMO_BATCH_ID



router = APIRouter(
    prefix="/batches",
    tags=["batches"],
)

DatabaseSession = Annotated[
    Session,
    Depends(get_database_session),
]

ImageStorage = Annotated[
    LocalImageStorage,
    Depends(get_image_storage),
]


@router.post(
    "",
    response_model=BatchResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_batch_route(session: DatabaseSession) -> BatchResponse:
    """Create an empty batch before the browser starts uploading files."""
    settings = get_settings()
    batch = create_batch(
        session=session,
        model_name=settings.model_path.name,
        confidence_threshold=settings.yolo_confidence,
        nms_iou_threshold=settings.yolo_iou_threshold,
        inference_image_size=settings.yolo_image_size,
    )
    return BatchResponse.model_validate(batch)


@router.post(
    "/{batch_id}/images",
    response_model=ImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_images_route(
    batch_id: UUID,
    files: Annotated[
        list[UploadFile],
        File(description="JPEG, PNG, or WebP orchard images"),
    ],
    session: DatabaseSession,       # dependency injection
    storage: ImageStorage,          #
) -> ImageUploadResponse:
    """Accept a group of photos and return the IDs assigned to them."""
    settings = get_settings()

    try:
        images = add_images(
            session=session,
            batch_id=batch_id,
            uploads=files,
            storage=storage,
            max_batch_images=settings.max_batch_images,
        )
    except BatchNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except BatchNotUploadingError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except (EmptyUploadError, EmptyImageError) as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    except (BatchImageLimitError, ImageTooLargeError) as error:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(error),
        ) from error
    except UnsupportedImageFormatError as error:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=str(error),
        ) from error
    except InvalidImageError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    accepted_images = [
        UploadedImageResponse(
            id=image.id,
            original_filename=image.original_filename,
        )
        for image in images
    ]

    return ImageUploadResponse(
        batch_id=batch_id,
        accepted_images=accepted_images,
        accepted_count=len(accepted_images),
    )


@router.post(
    "/{batch_id}/complete",
    response_model=BatchResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def complete_batch_route(
    batch_id: UUID,
    session: DatabaseSession,
) -> BatchResponse:
    """Close the batch to uploads and queue its images for YOLO."""
    try:
        batch = complete_batch(session, batch_id)
    except BatchNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except BatchNotUploadingError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except EmptyBatchError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error

    image_ids = get_queued_image_ids(session, batch_id)

    try:
        enqueue_image_tasks(image_ids)
    except BrokerOperationalError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Batch was finalized, but Redis is unavailable. "
                "Retry this completion request after Redis starts."
            ),
        ) from error

    return BatchResponse.model_validate(batch)


@router.get(
    "/demo",
    response_model=BatchResponse,
    status_code=status.HTTP_200_OK,
)
def get_demo_batch_route(session: DatabaseSession) -> BatchResponse:
    """Return the seeded sample batch or report that it is unavailable."""
    try:
        batch = get_batch(session, DEMO_BATCH_ID)
    except BatchNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sample photos are unavailable. The demo batch has not been seeded.",
        ) from error

    return BatchResponse.model_validate(batch)


@router.get(
    "/{batch_id}",
    response_model=BatchResponse,
    status_code=status.HTTP_200_OK,
)
def get_batch_route(
    batch_id: UUID,
    session: DatabaseSession,
) -> BatchResponse:
    """Return the current batch status and processing counts."""

    try:
        batch = get_batch(session, batch_id)
    except BatchNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error

    return BatchResponse.model_validate(batch)


@router.post(
    "/{batch_id}/compare",
    response_model=CompareImagesResponse,
    status_code=status.HTTP_200_OK,
)
def compare_images_route(
    batch_id: UUID,
    request: CompareImagesRequest,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
    storage: ImageStorage,
) -> CompareImagesResponse:
    """Validate the selected photos and ask the vision model to compare them."""
    photos: list[ComparisonPhoto] = []
    print("Requestt: ", request.model_dump())
    for image_id in request.image_ids:
        try:
            image = get_image(session, image_id)
            if image.batch_id != batch_id:
                raise ImageNotFoundError(f"Image {image_id} was not found in this batch.")
        except ImageNotFoundError as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(error),
            ) from error

        if image.status != ImageStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Image {image_id} has not completed processing.",
            )

        try:
            image_path = storage.resolve(image.storage_key)
            file_exists = image_path.is_file()
        except (ImageStorageError, OSError) as error:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="The stored image file could not be accessed.",
            ) from error

        if not file_exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The stored image file was not found.",
            )

        photos.append(
            ComparisonPhoto(
                path=image_path,
                detected_apple_count=image.detected_apple_count,
            )
        )

    # Release the database connection before waiting for Groq.
    session.rollback()

    try:
        comparison = compare_photos(
            photos=photos,
            question=request.question or DEFAULT_COMPARISON_QUESTION,
            settings=settings,
        )
    except VisionNotConfiguredError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except VisionImageError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(error),
        ) from error
    except VisionProviderError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error

    return CompareImagesResponse(comparison=comparison)



