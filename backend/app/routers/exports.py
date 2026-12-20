from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import ClipProject, ExportRecord, Project, User
from app.routers.uploads import _stream_file_range
from app.schemas import ExportOut, ExportRequest, TaskOut
from app.services.auth_service import get_current_user_optional
from app.services.billing_service import consume_use
from app.services.render_engine import resolve_export_preset
from app.workers.dispatcher import submit_task

router = APIRouter(prefix="/api", tags=["exports"])


def _serialize_export(e: ExportRecord) -> ExportOut:
    return ExportOut(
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


@router.post("/clips/{clip_id}/export")
def export_clip(
    clip_id: str,
    req: ExportRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    if current_user is None:
        raise HTTPException(
            status_code=401,
            detail="Please sign in to export clips. Free accounts include 1 free export per day.",
        )

    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    proj = db.get(Project, clip.project_id)
    if not proj or not proj.file_path:
        raise HTTPException(status_code=400, detail="Project source video missing")

    consume_use(db, current_user)

    settings = get_settings()
    cfg = resolve_export_preset(
        preset=req.preset,
        aspect_ratio=clip.aspect_ratio,
        base_w=clip.output_width,
        base_h=clip.output_height,
        src_fps=proj.fps or 30.0,
        req_width=req.width,
        req_height=req.height,
        req_fps=req.fps,
        req_bitrate=req.bitrate,
        req_codec=req.codec,
    )

    exp = ExportRecord(
        project_id=proj.id,
        clip_id=clip.id,
        preset=req.preset,
        resolution=f"{cfg['width']}x{cfg['height']}",
        width=cfg["width"],
        height=cfg["height"],
        fps=cfg["fps"],
        bitrate=cfg["bitrate"],
        codec=cfg["codec"],
        status="queued",
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)

    out_dir = settings.exports_dir / proj.id
    out_dir.mkdir(parents=True, exist_ok=True)
    exp.file_path = str(out_dir / f"clipgenius_{exp.id[:8]}_{cfg['width']}x{cfg['height']}.mp4")
    db.commit()

    task = submit_task(
        task_type="render_export",
        project_id=proj.id,
        clip_id=clip.id,
        payload={
            "export_id": exp.id,
            "clip_id": clip.id,
            "use_hw_accel": settings.PREFER_HW_ACCEL if req.use_hw_accel is None else req.use_hw_accel,
        },
    )
    return {"export": _serialize_export(exp), "task": TaskOut.model_validate(task)}


@router.get("/exports", response_model=List[ExportOut])
def list_exports(
    project_id: Optional[str] = Query(None),
    clip_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(ExportRecord)
    if project_id:
        q = q.filter(ExportRecord.project_id == project_id)
    if clip_id:
        q = q.filter(ExportRecord.clip_id == clip_id)
    rows = q.order_by(ExportRecord.created_at.desc()).limit(50).all()
    return [_serialize_export(r) for r in rows]


@router.get("/exports/{export_id}", response_model=ExportOut)
def get_export(export_id: str, db: Session = Depends(get_db)):
    exp = db.get(ExportRecord, export_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Export not found")
    return _serialize_export(exp)


@router.get("/exports/{export_id}/download")
def download_export(export_id: str, db: Session = Depends(get_db)):
    exp = db.get(ExportRecord, export_id)
    if not exp or not exp.file_path:
        raise HTTPException(status_code=404, detail="Export not found")
    fp = Path(exp.file_path)
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Exported MP4 missing on disk")
    return FileResponse(path=str(fp), media_type="video/mp4", filename=fp.name)


@router.get("/exports/{export_id}/stream")
def stream_export(export_id: str, request: Request, db: Session = Depends(get_db)):
    exp = db.get(ExportRecord, export_id)
    if not exp or not exp.file_path:
        raise HTTPException(status_code=404, detail="Export not found")
    fp = Path(exp.file_path)
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Exported MP4 missing on disk")
    return _stream_file_range(fp, request, content_type="video/mp4")
