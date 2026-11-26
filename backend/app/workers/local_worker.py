from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import logging
import threading
from typing import Any, Callable, Dict, Optional

from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import BackgroundTask

logger = logging.getLogger("clipgenius.worker")

TaskHandler = Callable[[str, Dict[str, Any], Callable[[int, str, str], None], Callable[[], bool]], Dict[str, Any]]


class LocalWorkerManager:
    def __init__(self) -> None:
        settings = get_settings()
        self._executor = ThreadPoolExecutor(max_workers=max(1, settings.MAX_LOCAL_WORKERS))
        self._handlers: Dict[str, TaskHandler] = {}
        self._cancel_flags: Dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def register(self, task_type: str, handler: TaskHandler) -> None:
        self._handlers[task_type] = handler

    def recover_stale_tasks(self) -> int:
        db = SessionLocal()
        try:
            stale = (
                db.query(BackgroundTask)
                .filter(BackgroundTask.status.in_(["queued", "running"]))
                .all()
            )
            count = 0
            for t in stale:
                t.status = "failed"
                t.stage = "Interrupted"
                t.error_message = "Server restarted while task was in progress. Click Retry to resume."
                t.updated_at = datetime.now(timezone.utc)
                count += 1
            db.commit()
            return count
        finally:
            db.close()

    def request_cancel(self, task_id: str) -> bool:
        with self._lock:
            ev = self._cancel_flags.get(task_id)
            if ev:
                ev.set()
        db = SessionLocal()
        try:
            task = db.get(BackgroundTask, task_id)
            if not task:
                return False
            if task.status in ("queued", "running"):
                task.status = "cancelled"
                task.stage = "Cancelled"
                task.message = "Cancelled by user"
                db.commit()
                return True
            return False
        finally:
            db.close()

    def submit(
        self,
        task_type: str,
        project_id: Optional[str] = None,
        clip_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> BackgroundTask:
        if task_type not in self._handlers:
            raise ValueError(f"No handler registered for task type '{task_type}'")

        db = SessionLocal()
        try:
            task = BackgroundTask(
                task_type=task_type,
                project_id=project_id,
                clip_id=clip_id,
                status="queued",
                progress=0,
                stage="Queued",
                message=f"Task {task_type} queued",
                payload_json=payload or {},
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            task_id = task.id
        finally:
            db.close()

        self._dispatch(task_id)
        db2 = SessionLocal()
        try:
            return db2.get(BackgroundTask, task_id)  # type: ignore[return-value]
        finally:
            db2.close()

    def retry(self, task_id: str) -> BackgroundTask:
        db = SessionLocal()
        try:
            task = db.get(BackgroundTask, task_id)
            if not task:
                raise KeyError(f"Task {task_id} not found")
            if task.status == "running":
                return task
            task.status = "queued"
            task.progress = 0
            task.stage = "Queued (Retry)"
            task.message = "Retrying task"
            task.error_message = None
            task.result_json = None
            db.commit()
            db.refresh(task)
        finally:
            db.close()

        self._dispatch(task_id)
        db2 = SessionLocal()
        try:
            return db2.get(BackgroundTask, task_id)  # type: ignore[return-value]
        finally:
            db2.close()

    def _dispatch(self, task_id: str) -> None:
        ev = threading.Event()
        with self._lock:
            self._cancel_flags[task_id] = ev
        self._executor.submit(self._run_task, task_id, ev)

    def _run_task(self, task_id: str, cancel_event: threading.Event) -> None:
        db = SessionLocal()
        try:
            task = db.get(BackgroundTask, task_id)
            if not task or task.status == "cancelled":
                return
            handler = self._handlers.get(task.task_type)
            if not handler:
                task.status = "failed"
                task.error_message = f"Missing handler for {task.task_type}"
                db.commit()
                return
            task.status = "running"
            task.stage = "Starting"
            task.progress = 2
            db.commit()
            payload = dict(task.payload_json or {})
        finally:
            db.close()

        def update_progress(pct: int, stage: str, msg: str = "") -> None:
            pdb = SessionLocal()
            try:
                t = pdb.get(BackgroundTask, task_id)
                if t and t.status != "cancelled":
                    t.progress = max(0, min(100, int(pct)))
                    t.stage = stage[:128]
                    t.message = msg
                    pdb.commit()
            finally:
                pdb.close()

        def is_cancelled() -> bool:
            return cancel_event.is_set()

        try:
            result = handler(task_id, payload, update_progress, is_cancelled)
            fdb = SessionLocal()
            try:
                t = fdb.get(BackgroundTask, task_id)
                if t:
                    if cancel_event.is_set() or t.status == "cancelled":
                        t.status = "cancelled"
                        t.stage = "Cancelled"
                    else:
                        t.status = "completed"
                        t.progress = 100
                        t.stage = "Completed"
                        t.result_json = result
                    fdb.commit()
            finally:
                fdb.close()
        except Exception as exc:
            logger.exception("Task %s failed: %s", task_id, exc)
            edb = SessionLocal()
            try:
                t = edb.get(BackgroundTask, task_id)
                if t and t.status != "cancelled":
                    t.status = "failed"
                    t.stage = "Failed"
                    t.error_message = str(exc)
                    t.message = str(exc)
                    edb.commit()
            finally:
                edb.close()
        finally:
            with self._lock:
                self._cancel_flags.pop(task_id, None)


local_worker = LocalWorkerManager()
