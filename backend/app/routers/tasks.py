from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import BackgroundTask
from app.schemas import TaskOut
from app.workers.dispatcher import cancel_task, retry_task

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("", response_model=List[TaskOut])
def list_tasks(
    project_id: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(BackgroundTask)
    if project_id:
        q = q.filter(BackgroundTask.project_id == project_id)
    return q.order_by(BackgroundTask.created_at.desc()).limit(limit).all()


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: str, db: Session = Depends(get_db)):
    task = db.get(BackgroundTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/{task_id}/retry", response_model=TaskOut)
def retry_background_task(task_id: str):
    try:
        return retry_task(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found")


@router.post("/{task_id}/cancel")
def cancel_background_task(task_id: str):
    ok = cancel_task(task_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Task not found or already finished")
    return {"cancelled": True, "id": task_id}
