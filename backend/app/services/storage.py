from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from uuid import UUID
import warnings

from fastapi import UploadFile
from PIL import Image as PillowImage
from PIL import UnidentifiedImageError

from app.config import get_settings


class ImageStorageError(Exception):
    """Base error for rejected or failed image storage operations."""


class EmptyImageError(ImageStorageError):
    """Raised when an uploaded file has no content."""


class ImageTooLargeError(ImageStorageError):
    """Raised when an uploaded file exceeds the configured limit."""


class InvalidImageError(ImageStorageError):
    """Raised when Pillow cannot decode an uploaded file."""


class UnsupportedImageFormatError(ImageStorageError):
    """Raised when the decoded image format is not allowed."""


@dataclass(frozen=True, slots=True)
class StoredImage:
    storage_key: str
    content_type: str
    size_bytes: int
    width: int
    height: int


class LocalImageStorage:
    _chunk_size = 1024 * 1024
    _format_details = {
        "JPEG": (".jpg", "image/jpeg"),
        "PNG": (".png", "image/png"),
        "WEBP": (".webp", "image/webp"),
    }

    def __init__(self, root: Path, max_file_size_bytes: int) -> None:
        """Set the upload root and the maximum accepted file size."""
        self.root = root.resolve()
        self.max_file_size_bytes = max_file_size_bytes

    def save(
        self,
        batch_id: UUID,
        image_id: UUID,
        upload: UploadFile,
    ) -> StoredImage:
        """Validate an upload, save it to disk, and return its storage metadata."""
        batch_directory = self.root / "batches" / str(batch_id)
        batch_directory.mkdir(parents=True, exist_ok=True)

        temporary_path = batch_directory / f".{image_id}.upload"
        size_bytes = 0

        try:
            upload.file.seek(0)

            with temporary_path.open("xb") as destination:
                while chunk := upload.file.read(self._chunk_size):
                    size_bytes += len(chunk)

                    if size_bytes > self.max_file_size_bytes:
                        raise ImageTooLargeError(
                            f"Image exceeds the {self.max_file_size_bytes} byte limit."
                        )

                    destination.write(chunk)

            if size_bytes == 0:
                raise EmptyImageError("Uploaded image is empty.")

            image_format, width, height = self._inspect(temporary_path)

            try:
                extension, content_type = self._format_details[image_format]
            except KeyError as error:
                raise UnsupportedImageFormatError(
                    f"Unsupported image format: {image_format}."
                ) from error

            final_path = batch_directory / f"{image_id}{extension}"
            temporary_path.replace(final_path)

            storage_key = final_path.relative_to(self.root).as_posix()

            return StoredImage(
                storage_key=storage_key,
                content_type=content_type,
                size_bytes=size_bytes,
                width=width,
                height=height,
            )
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

    def delete(self, storage_key: str) -> None:
        """Remove the file for a storage key if it exists."""
        path = self.resolve(storage_key)

        path.unlink(missing_ok=True)

    def resolve(self, storage_key: str) -> Path:
        """Turn a storage key into a path under the upload root."""
        path = (self.root / storage_key).resolve()

        if not path.is_relative_to(self.root):
            raise ImageStorageError("Storage key points outside the upload directory.")

        return path

    @staticmethod
    def _inspect(path: Path) -> tuple[str, int, int]:
        """Check the saved image format and read its pixel dimensions."""
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", PillowImage.DecompressionBombWarning)

                with PillowImage.open(path) as image:
                    image.verify()

                with PillowImage.open(path) as image:
                    image_format = image.format
                    width, height = image.size
        except (UnidentifiedImageError, OSError, PillowImage.DecompressionBombError) as error:
            raise InvalidImageError("Uploaded file is not a valid image.") from error
        except PillowImage.DecompressionBombWarning as error:
            raise InvalidImageError("Uploaded image dimensions are unsafe.") from error

        if image_format is None:
            raise InvalidImageError("Uploaded image format could not be identified.")

        return image_format, width, height


@lru_cache
def get_image_storage() -> LocalImageStorage:
    """Build local upload storage using the configured directory and file limit."""
    settings = get_settings()

    return LocalImageStorage(
        root=settings.upload_directory,
        max_file_size_bytes=settings.max_upload_size_mb * 1024 * 1024,
    )
