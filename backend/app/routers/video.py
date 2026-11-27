from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import Project
from app.schemas import FrameExtractRequest, TaskOut, TrimRequest
from app.services.media_service import to_media_url
from app.services.video_engine import (
    compute_waveform,
    extract_frame,
    generate_filmstrip,
    get_or_extract_project_wav,
)
from app.workers.dispatcher import submit_task

router = APIRouter(prefix="/api/projects/{project_id}", tags=["video-engine"])


def _require_project_video(db: Session, project_id: str) -> Project:
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    if not proj.file_path:
        raise HTTPException(status_code=400, detail="Project has no uploaded video yet")
    return proj


@router.post("/frame")
def extract_project_frame(
    project_id: str,
    req: FrameExtractRequest,
    db: Session = Depends(get_db),
):
    proj = _require_project_video(db, project_id)
    settings = get_settings()
    ts = max(0.0, min(req.timestamp_sec, max(0.0, proj.duration_sec - 0.05)))
    out = settings.frames_dir / project_id / f"frame_{int(ts * 1000)}.jpg"
    extract_frame(proj.file_path, ts, out, max_width=req.max_width)
    return {
        "timestamp_sec": round(ts, 3),
        "file_path": str(out),
        "url": to_media_url(str(out)),
        "width": proj.width,
        "height": proj.height,
    }


@router.get("/filmstrip")
def get_project_filmstrip(
    project_id: str,
    start: float = Query(0.0, ge=0.0),
    end: float = Query(0.0, ge=0.0),
    count: int = Query(12, ge=2, le=24),
    db: Session = Depends(get_db),
):
    proj = _require_project_video(db, project_id)
    e = proj.duration_sec if end <= start else min(end, proj.duration_sec)
    items = generate_filmstrip(proj.file_path, project_id, start, e, count=count)
    return {"items": items}


@router.get("/waveform")
def get_project_waveform(
    project_id: str,
    start: float = Query(0.0, ge=0.0),
    end: float = Query(0.0, ge=0.0),
    bins: int = Query(200, ge=16, le=1000),
    db: Session = Depends(get_db),
):
    proj = _require_project_video(db, project_id)
    if not proj.audio_codec:
        return {"start_sec": start, "end_sec": end or proj.duration_sec, "duration_sec": proj.duration_sec, "peaks": [0.0] * bins}
    settings = get_settings()
    cached_wav = settings.audio_dir / project_id / "source_16k.wav"
    if proj.duration_sec > 300.0 and not cached_wav.exists():
        # Avoid blocking page load on multi-hour WAV extraction; populated automatically once AI analysis runs
        return {"start_sec": start, "end_sec": end or proj.duration_sec, "duration_sec": proj.duration_sec, "peaks": [], "pending": True}
    wav = get_or_extract_project_wav(project_id, proj.file_path)
    e = None if end <= start else end
    return compute_waveform(wav, start_sec=start, end_sec=e, bins=bins)


@router.post("/trim", response_model=TaskOut)
def trim_project_video(
    project_id: str,
    req: TrimRequest,
    db: Session = Depends(get_db),
):
    proj = _require_project_video(db, project_id)
    if req.end_sec <= req.start_sec:
        raise HTTPException(status_code=400, detail="end_sec must be greater than start_sec")
    if req.start_sec >= proj.duration_sec:
        raise HTTPException(status_code=400, detail="start_sec exceeds video duration")
    end = min(req.end_sec, proj.duration_sec)
    return submit_task(
        task_type="trim_video",
        project_id=project_id,
        payload={"project_id": project_id, "start_sec": req.start_sec, "end_sec": end},
    )
