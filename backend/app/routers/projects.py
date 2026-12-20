import shutil
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import BackgroundTask, ClipProject, ExportRecord, Highlight, Project, User
from app.services.auth_service import get_current_user_optional
from app.schemas import (
    DashboardStatsOut,
    ExportOut,
    ProjectCreateRequest,
    ProjectOut,
    ProjectUpdateRequest,
    TaskOut,
)
from app.services.media_service import get_storage_usage_bytes, is_path_within_storage

router = APIRouter(prefix="/api", tags=["projects"])


def serialize_project(db: Session, p: Project) -> ProjectOut:
    h_count = db.query(func.count(Highlight.id)).filter(Highlight.project_id == p.id).scalar() or 0
    c_count = db.query(func.count(ClipProject.id)).filter(ClipProject.project_id == p.id).scalar() or 0
    e_count = db.query(func.count(ExportRecord.id)).filter(ExportRecord.project_id == p.id).scalar() or 0
    return ProjectOut(
        id=p.id,
        name=p.name,
        source_type=p.source_type,
        source_url=p.source_url,
        file_path=p.file_path,
        original_filename=p.original_filename,
        file_size_bytes=p.file_size_bytes,
        duration_sec=p.duration_sec,
        width=p.width,
        height=p.height,
        fps=p.fps,
        video_codec=p.video_codec,
        audio_codec=p.audio_codec,
        audio_sample_rate=p.audio_sample_rate,
        audio_channels=p.audio_channels,
        audio_bitrate=p.audio_bitrate,
        status=p.status,
        error_message=p.error_message,
        analysis_provider=p.analysis_provider,
        highlight_count=int(h_count),
        clip_count=int(c_count),
        export_count=int(e_count),
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


@router.get("/dashboard/stats", response_model=DashboardStatsOut)
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    proj_q = db.query(Project)
    if current_user is not None:
        proj_q = proj_q.filter(or_(Project.user_id == current_user.id, Project.user_id.is_(None)))
    total_projects = proj_q.count()
    total_highlights = db.query(func.count(Highlight.id)).scalar() or 0
    total_clips = db.query(func.count(ClipProject.id)).scalar() or 0
    total_exports = db.query(func.count(ExportRecord.id)).scalar() or 0
    active_tasks_q = (
        db.query(BackgroundTask)
        .filter(BackgroundTask.status.in_(["queued", "running"]))
        .order_by(BackgroundTask.created_at.desc())
        .all()
    )
    recent_projs = proj_q.order_by(Project.updated_at.desc()).limit(6).all()
    recent_exps = db.query(ExportRecord).order_by(ExportRecord.created_at.desc()).limit(6).all()

    exp_outs: List[ExportOut] = []
    for e in recent_exps:
        exp_outs.append(
            ExportOut(
                id=e.id,
                project_id=e.project_id,
                clip_id=e.clip_id,
                preset=e.preset,
                resolution=e.resolution,
                width=e.width,
                height=e.height,
                fps=e.fps,
                bitrate=e.bitrate,
                codec=e.codec,
                hw_accel_used=e.hw_accel_used,
                file_path=e.file_path,
                file_size_bytes=e.file_size_bytes,
                duration_sec=e.duration_sec,
                status=e.status,
                error_message=e.error_message,
                download_url=f"/api/exports/{e.id}/download" if e.status == "completed" else None,
                stream_url=f"/api/exports/{e.id}/stream" if e.status == "completed" else None,
                created_at=e.created_at,
            )
        )

    return DashboardStatsOut(
        total_projects=int(total_projects),
        total_highlights=int(total_highlights),
        total_clips=int(total_clips),
        total_exports=int(total_exports),
        active_tasks=len(active_tasks_q),
        storage_used_bytes=get_storage_usage_bytes(),
        recent_projects=[serialize_project(db, p) for p in recent_projs],
        recent_exports=exp_outs,
        active_task_list=[TaskOut.model_validate(t) for t in active_tasks_q],
    )


@router.get("/projects", response_model=List[ProjectOut])
def list_projects(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    q = db.query(Project)
    if current_user is not None:
        q = q.filter(or_(Project.user_id == current_user.id, Project.user_id.is_(None)))
    rows = q.order_by(Project.updated_at.desc()).all()
    return [serialize_project(db, p) for p in rows]


@router.post("/projects", response_model=ProjectOut)
def create_project(
    req: ProjectCreateRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    proj = Project(
        user_id=current_user.id if current_user else None,
        name=req.name.strip(),
        source_type=req.source_type,
        source_url=req.source_url,
        status="created",
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return serialize_project(db, proj)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    return serialize_project(db, proj)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, req: ProjectUpdateRequest, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    if req.name is not None:
        proj.name = req.name.strip()
    db.commit()
    db.refresh(proj)
    return serialize_project(db, proj)


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    settings = get_settings()

    # Delete project-owned storage folders safely (never touch external files)
    for folder in (
        settings.uploads_dir / project_id,
        settings.frames_dir / project_id,
        settings.audio_dir / project_id,
        settings.exports_dir / project_id,
    ):
        if folder.exists() and is_path_within_storage(folder):
            shutil.rmtree(folder, ignore_errors=True)

    if proj.file_path:
        fp = Path(proj.file_path)
        if fp.exists() and is_path_within_storage(fp):
            try:
                fp.unlink()
            except OSError:
                pass

    db.delete(proj)
    db.commit()
    return {"deleted": True, "id": project_id}
