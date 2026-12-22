from contextlib import ExitStack

from fastapi import UploadFile
from sqlalchemy import text

from app.config import PROJECT_ROOT, get_settings
from app.database import SessionFactory, engine
from app.demo import DEMO_BATCH_ID
from app.models.batch import Batch, BatchStatus
from app.services.batch_service import add_images, complete_batch, create_batch, get_queued_image_ids
from app.services.image_service import list_batch_images
from app.services.storage import get_image_storage
from app.services.task_dispatcher import enqueue_image_tasks


DEMO_IMAGE_DIRECTORY = PROJECT_ROOT / "data/extracted/detection/test/images"
DEMO_IMAGE_FILENAMES = (
    "dataset1_back_1.png",
    "dataset1_back_811.png",
    "dataset1_front_1051.png",
    "dataset2_back_0.png",
    "dataset2_back_1500.png",
    "dataset2_front_990.png",
    "dataset3_back_420.png",
    "dataset3_back_1320.png",
    "dataset3_front_450.png",
    "dataset4_front_150.png",
    "dataset4_front_810.png",
    "dataset4_front_1230.png",
)


def seed_demo_batch() -> None:
    """Create or resume the sample batch and queue its photos for YOLO."""
    settings = get_settings()

    # Keep concurrent seed commands from uploading copies while the services commit.
    with engine.begin() as lock_connection, SessionFactory() as session:
        lock_connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": DEMO_BATCH_ID.int >> 65},
        )
        batch = session.get(Batch, DEMO_BATCH_ID)
        if batch is not None and batch.status == BatchStatus.COMPLETED:
            print(f"Sample batch ready: {batch.id} ({batch.processed_images} photos)")
            return

        if batch is not None and batch.status in {BatchStatus.FAILED, BatchStatus.PARTIALLY_FAILED}:
            raise SystemExit(f"Sample batch {batch.id} has failed images. Check the worker logs.")

        if batch is None or batch.status == BatchStatus.UPLOADING:
            uploaded_names = (
                {image.original_filename for image in list_batch_images(session, batch.id)}
                if batch is not None
                else set()
            )
            paths = [DEMO_IMAGE_DIRECTORY / name for name in DEMO_IMAGE_FILENAMES if name not in uploaded_names]
            missing = [path.name for path in paths if not path.is_file()]
            if missing:
                raise SystemExit(f"Missing sample photos in {DEMO_IMAGE_DIRECTORY}: {', '.join(missing)}")

            if batch is None:
                create_batch(
                    session,
                    model_name=settings.model_path.name,
                    confidence_threshold=settings.yolo_confidence,
                    nms_iou_threshold=settings.yolo_iou_threshold,
                    inference_image_size=settings.yolo_image_size,
                    batch_id=DEMO_BATCH_ID,
                )

            if paths:
                with ExitStack() as stack:
                    uploads = [
                        UploadFile(stack.enter_context(path.open("rb")), filename=path.name)
                        for path in paths
                    ]
                    add_images(session, DEMO_BATCH_ID, uploads, get_image_storage(), settings.max_batch_images)
            complete_batch(session, DEMO_BATCH_ID)

        image_ids = get_queued_image_ids(session, DEMO_BATCH_ID)
        session.rollback()
        enqueue_image_tasks(image_ids)
        print(f"Sample batch {DEMO_BATCH_ID}: sent {len(image_ids)} queued photo tasks to Celery.")


if __name__ == "__main__":
    seed_demo_batch()
