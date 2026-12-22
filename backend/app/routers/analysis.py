from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import Highlight, Project, TranscriptSegment, User
from app.services.auth_service import get_verified_user
from app.services.billing_service import consume_daily_analysis
from app.schemas import (
    AnalyzeRequest,
    HighlightCreateRequest,
    HighlightOut,
    HighlightUpdateRequest,
    TaskOut,
    TranscriptSegmentOut,
)
from app.services.media_service import to_media_url
from app.services.video_engine import extract_frame
from app.workers.dispatcher import submit_task

router = APIRouter(prefix="/api", tags=["ai-analysis"])


def _serialize_highlight(h: Highlight) -> HighlightOut:
    return HighlightOut(
        id=h.id,
        project_id=h.project_id,
        start_sec=h.start_sec,
        end_sec=h.end_sec,
        duration_sec=h.duration_sec,
        ai_score=h.ai_score,
        score_breakdown_json=h.score_breakdown_json or {},
        title=h.title,
        description=h.description,
        transcript_preview=h.transcript_preview,
        reason=h.reason,
        thumbnail_path=h.thumbnail_path,
        thumbnail_url=to_media_url(h.thumbnail_path),
        source=h.source,
        selected=h.selected,
        created_at=h.created_at,
    )


@router.post("/projects/{project_id}/analyze", response_model=TaskOut)
def analyze_project(
    project_id: str,
    req: AnalyzeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_verified_user),
):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    if not proj.file_path:
        raise HTTPException(status_code=400, detail="Project has no uploaded video")
    consume_daily_analysis(db, current_user)
    return submit_task(
        task_type="analyze_video",
        project_id=project_id,
        payload={
            "project_id": project_id,
            "target_duration": req.target_duration,
            "max_highlights": req.max_highlights,
            "whisper_model": req.whisper_model,
            "full_transcribe": req.full_transcribe,
        },
    )


@router.get("/projects/{project_id}/highlights", response_model=List[HighlightOut])
def list_highlights(
    project_id: str,
    sort: str = Query("score", pattern="^(score|earliest|latest|shortest|longest)$"),
    db: Session = Depends(get_db),
):
    q = db.query(Highlight).filter(Highlight.project_id == project_id)
    if sort == "score":
        q = q.order_by(Highlight.ai_score.desc())
    elif sort == "earliest":
        q = q.order_by(Highlight.start_sec.asc())
    elif sort == "latest":
        q = q.order_by(Highlight.start_sec.desc())
    elif sort == "shortest":
        q = q.order_by(Highlight.duration_sec.asc())
    elif sort == "longest":
        q = q.order_by(Highlight.duration_sec.desc())
    return [_serialize_highlight(h) for h in q.all()]


@router.post("/projects/{project_id}/highlights", response_model=HighlightOut)
def create_manual_highlight(
    project_id: str,
    req: HighlightCreateRequest,
    db: Session = Depends(get_db),
):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    if req.end_sec <= req.start_sec:
        raise HTTPException(status_code=400, detail="end_sec must be greater than start_sec")

    end_sec = min(req.end_sec, proj.duration_sec or req.end_sec)
    dur = round(end_sec - req.start_sec, 2)
    segs = (
        db.query(TranscriptSegment)
        .filter(
            TranscriptSegment.project_id == project_id,
            TranscriptSegment.end_sec >= req.start_sec,
            TranscriptSegment.start_sec <= end_sec,
        )
        .order_by(TranscriptSegment.start_sec.asc())
        .all()
    )
    transcript_preview = " ".join(s.text for s in segs).strip() or "Manual highlight range"

    thumb_path_str = None
    if proj.file_path:
        settings = get_settings()
        mid = (req.start_sec + end_sec) / 2.0
        tp = settings.frames_dir / project_id / "highlights" / f"manual_{int(mid * 100)}.jpg"
        try:
            extract_frame(proj.file_path, mid, tp, max_width=480)
            thumb_path_str = str(tp)
        except Exception:
            pass

    hl = Highlight(
        project_id=project_id,
        start_sec=round(req.start_sec, 2),
        end_sec=round(end_sec, 2),
        duration_sec=dur,
        ai_score=75.0,
        score_breakdown_json={"manual": 100},
        title=req.title.strip(),
        description=req.description or f"Manual {dur:.1f}s clip",
        transcript_preview=transcript_preview[:500],
        reason=req.reason,
        thumbnail_path=thumb_path_str,
        source="manual",
        selected=True,
    )
    db.add(hl)
    db.commit()
    db.refresh(hl)
    return _serialize_highlight(hl)


@router.patch("/highlights/{highlight_id}", response_model=HighlightOut)
def update_highlight(
    highlight_id: str,
    req: HighlightUpdateRequest,
    db: Session = Depends(get_db),
):
    hl = db.get(Highlight, highlight_id)
    if not hl:
        raise HTTPException(status_code=404, detail="Highlight not found")
    if req.start_sec is not None:
        hl.start_sec = round(req.start_sec, 2)
    if req.end_sec is not None:
        hl.end_sec = round(req.end_sec, 2)
    if hl.end_sec <= hl.start_sec:
        raise HTTPException(status_code=400, detail="end_sec must be greater than start_sec")
    hl.duration_sec = round(hl.end_sec - hl.start_sec, 2)
    if req.title is not None:
        hl.title = req.title.strip()
    if req.description is not None:
        hl.description = req.description
    if req.selected is not None:
        hl.selected = req.selected
    db.commit()
    db.refresh(hl)
    return _serialize_highlight(hl)


@router.delete("/highlights/{highlight_id}")
def delete_highlight(highlight_id: str, db: Session = Depends(get_db)):
    hl = db.get(Highlight, highlight_id)
    if not hl:
        raise HTTPException(status_code=404, detail="Highlight not found")
    db.delete(hl)
    db.commit()
    return {"deleted": True}


@router.get("/projects/{project_id}/transcript", response_model=List[TranscriptSegmentOut])
def get_transcript(project_id: str, db: Session = Depends(get_db)):
    return (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.project_id == project_id)
        .order_by(TranscriptSegment.start_sec.asc())
        .all()
    )
