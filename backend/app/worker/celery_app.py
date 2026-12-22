from celery import Celery

from app.config import get_settings


settings = get_settings()

celery_app = Celery(
    "orchard_lens",
    broker=settings.redis_url,
    include=["app.tasks.process_image", "app.tasks.process_image_colors"],
)

celery_app.conf.update(
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    broker_transport_options={
        "max_retries": 3,
        "interval_start": 0,
        "interval_step": 0.2,
        "interval_max": 0.5,
    },
    task_acks_late=True,
    task_ignore_result=True,
    task_publish_retry=True,
    task_publish_retry_policy={
        "max_retries": 3,
        "interval_start": 0,
        "interval_step": 0.2,
        "interval_max": 0.5,
    },
    task_reject_on_worker_lost=True,
    task_serializer="json",
    timezone="Europe/Warsaw",
    worker_prefetch_multiplier=1,
)
