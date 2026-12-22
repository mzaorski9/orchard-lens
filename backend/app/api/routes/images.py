from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database import get_database_session
from app.models.image import Image
from app.schemas.image import BatchImagesResponse, ImageDetailResponse
from app.services.batch_service import BatchNotFoundError
from app.services.image_service import (
    ImageNotFoundError,
    get_image,
    get_image_with_detections,
    list_batch_images,
)
from app.services.storage import LocalImageStorage, get_image_storage


router = APIRouter(tags=["images"])

DatabaseSession = Annotated[
    Session,
    Depends(get_database_session),
]

ImageStorage = Annotated[
    LocalImageStorage,
    Depends(get_image_storage),
]


@router.get(
    "/batches/{batch_id}/images",
    response_model=BatchImagesResponse,
    status_code=status.HTTP_200_OK,
)
def list_batch_images_route(
    batch_id: UUID,
    session: DatabaseSession,
) -> dict[str, UUID | int | list[Image]]:
    """Return the image summaries for a single batch."""
    try:
        images = list_batch_images(session, batch_id)
    except BatchNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    return {
        "batch_id": batch_id,
        "image_count": len(images),
        "images": images,
    }


@router.get(
    "/images/{image_id}",
    response_model=ImageDetailResponse,
    status_code=status.HTTP_200_OK,
)
def get_image_route(
    image_id: UUID,
    session: DatabaseSession,
) -> Image:
    """Return an image and its saved detection boxes for the preview."""
    try:
        return get_image_with_detections(session, image_id)
    except ImageNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error


@router.get(
    "/images/{image_id}/content",
    response_class=FileResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_200_OK: {
            "content": {
                "image/jpeg": {},
                "image/png": {},
                "image/webp": {},
            },
            "description": "The original uploaded image.",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "The image record or stored file was not found.",
        },
    },
)
def get_image_content_route(
    image_id: UUID,
    session: DatabaseSession,
    storage: ImageStorage,
) -> FileResponse:
    """Stream the original image file so the browser can display it."""
    try:
        image = get_image(session, image_id)
    except ImageNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    image_path = storage.resolve(image.storage_key)

    if not image_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The stored image file was not found.",
        )

    return FileResponse(
        path=image_path,
        media_type=image.content_type,
        filename=image.original_filename,
        content_disposition_type="inline",
    )
