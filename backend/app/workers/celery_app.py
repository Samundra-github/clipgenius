from celery import Celery
from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "clipgenius",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
)


@celery_app.task(name="clipgenius.run_task")
def run_celery_task(task_id: str, task_type: str, payload: dict):
    from app.workers.dispatcher import execute_registered_handler

    return execute_registered_handler(task_id, task_type, payload)
