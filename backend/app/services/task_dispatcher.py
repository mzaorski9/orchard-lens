from uuid import UUID

from app.worker.celery_app import celery_app


def enqueue_image_tasks(image_ids: list[UUID]) -> None:
    """Publish one YOLO job per image ID to Celery through Redis."""
    for image_id in image_ids:
        celery_app.send_task(
            "orchard_lens.process_image",
            args=[str(image_id)],
        )


def enqueue_color_tasks(image_ids: list[UUID], token: UUID) -> None:
    """Publish one CLIP job per image with the token for its reservation."""
    for image_id in image_ids:
        celery_app.send_task(
            "orchard_lens.process_image_colors",
            args=[str(image_id), str(token)],
        )
