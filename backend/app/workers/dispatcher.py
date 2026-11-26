from typing import Any, Callable, Dict, Optional

from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import BackgroundTask
from app.workers.local_worker import local_worker

_REGISTRY: Dict[str, Callable] = {}


def register_task_handler(task_type: str, handler: Callable) -> None:
    _REGISTRY[task_type] = handler
    local_worker.register(task_type, handler)


def execute_registered_handler(task_id: str, task_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    handler = _REGISTRY.get(task_type)
    if not handler:
        raise ValueError(f"Unknown task_type: {task_type}")

    def progress_cb(pct: int, stage: str, msg: str = "") -> None:
        db = SessionLocal()
        try:
            t = db.get(BackgroundTask, task_id)
            if t:
                t.progress = max(0, min(100, int(pct)))
                t.stage = stage[:128]
                t.message = msg
                db.commit()
        finally:
            db.close()

    return handler(task_id, payload, progress_cb, lambda: False)


def submit_task(
    task_type: str,
    project_id: Optional[str] = None,
    clip_id: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> BackgroundTask:
    settings = get_settings()
    if settings.WORKER_BACKEND == "celery":
        db = SessionLocal()
        try:
            task = BackgroundTask(
                task_type=task_type,
                project_id=project_id,
                clip_id=clip_id,
                status="queued",
                progress=0,
                stage="Queued (Celery)",
                message=f"Dispatched {task_type} to Celery",
                payload_json=payload or {},
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            from app.workers.celery_app import run_celery_task
            run_celery_task.delay(task.id, task_type, payload or {})
            return task
        finally:
            db.close()
    return local_worker.submit(task_type=task_type, project_id=project_id, clip_id=clip_id, payload=payload)


def retry_task(task_id: str) -> BackgroundTask:
    settings = get_settings()
    if settings.WORKER_BACKEND == "celery":
        db = SessionLocal()
        try:
            task = db.get(BackgroundTask, task_id)
            if not task:
                raise KeyError(f"Task {task_id} not found")
            task.status = "queued"
            task.progress = 0
            task.error_message = None
            db.commit()
            from app.workers.celery_app import run_celery_task
            run_celery_task.delay(task.id, task.task_type, task.payload_json or {})
            db.refresh(task)
            return task
        finally:
            db.close()
    return local_worker.retry(task_id)


def cancel_task(task_id: str) -> bool:
    return local_worker.request_cancel(task_id)
