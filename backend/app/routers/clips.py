import uuid
from pathlib import Path
from typing import Any, Dict, List

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import ClipProject, Highlight, Project
from app.schemas import (
    ClipCreateRequest,
    ClipOut,
    ClipUpdateRequest,
    DetectRegionsRequest,
    KeyframeRequest,
    PreviewFrameRequest,
    SubtitlesUpdateRequest,
    TaskOut,
)
from app.services.composition_engine import render_preview_frame, resolve_output_dimensions
from app.services.media_service import sanitize_filename, to_media_url, validate_audio_extension
from app.services.subtitle_service import (
    SUBTITLE_PRESETS,
    generate_clip_subtitles,
    normalize_subtitles_json,
    resync_subtitles_for_trim,
)
from app.services.video_engine import extract_frame
from app.services.vision_detector import detect_facecam_and_gameplay
from app.workers.dispatcher import submit_task

router = APIRouter(prefix="/api", tags=["clips-and-crops"])


@router.get("/projects/{project_id}/clips", response_model=List[ClipOut])
def list_project_clips(project_id: str, db: Session = Depends(get_db)):
    return (
        db.query(ClipProject)
        .filter(ClipProject.project_id == project_id)
        .order_by(ClipProject.updated_at.desc())
        .all()
    )


@router.post("/projects/{project_id}/clips", response_model=ClipOut)
def create_clip(project_id: str, req: ClipCreateRequest, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    start_sec = req.start_sec
    end_sec = req.end_sec
    name = req.name

    if req.highlight_id:
        hl = db.get(Highlight, req.highlight_id)
        if not hl or hl.project_id != project_id:
            raise HTTPException(status_code=404, detail="Highlight not found")
        if start_sec is None:
            start_sec = hl.start_sec
        if end_sec is None:
            end_sec = hl.end_sec
        if not name:
            name = hl.title

    if start_sec is None:
        start_sec = 0.0
    if end_sec is None:
        end_sec = min(45.0, proj.duration_sec or 45.0)
    if end_sec <= start_sec:
        raise HTTPException(status_code=400, detail="end_sec must be greater than start_sec")

    out_w, out_h = resolve_output_dimensions(req.aspect_ratio, req.output_width, req.output_height)
    clip = ClipProject(
        project_id=project_id,
        highlight_id=req.highlight_id,
        name=(name or "Untitled Clip")[:255],
        start_sec=round(float(start_sec), 2),
        end_sec=round(float(end_sec), 2),
        layout=req.layout,
        aspect_ratio=req.aspect_ratio,
        output_width=out_w,
        output_height=out_h,
        split_preset=req.split_preset,
        split_ratio=req.split_ratio,
    )

    if proj.file_path:
        try:
            det = detect_facecam_and_gameplay(proj.file_path, clip.start_sec, clip.end_sec)
            clip.facecam_crop_json = det["facecam_crop"]
            clip.gameplay_crop_json = det["gameplay_crop"]
        except Exception:
            pass

    db.add(clip)
    db.commit()
    db.refresh(clip)
    return clip


@router.get("/clips/{clip_id}", response_model=ClipOut)
def get_clip(clip_id: str, db: Session = Depends(get_db)):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    return clip


@router.patch("/clips/{clip_id}", response_model=ClipOut)
def update_clip(clip_id: str, req: ClipUpdateRequest, db: Session = Depends(get_db)):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    if req.name is not None:
        clip.name = req.name.strip() or clip.name
    old_start = clip.start_sec
    if req.start_sec is not None:
        clip.start_sec = round(max(0.0, req.start_sec), 2)
    if req.end_sec is not None:
        clip.end_sec = round(req.end_sec, 2)
    if clip.end_sec <= clip.start_sec:
        raise HTTPException(status_code=400, detail="end_sec must be greater than start_sec")
    if (req.start_sec is not None or req.end_sec is not None) and req.subtitles_json is None:
        clip.subtitles_json = resync_subtitles_for_trim(
            clip.subtitles_json or {}, old_start, clip.start_sec, clip.end_sec
        )
    if req.layout is not None:
        clip.layout = req.layout
    if req.aspect_ratio is not None:
        clip.aspect_ratio = req.aspect_ratio
    if req.output_width is not None or req.output_height is not None or req.aspect_ratio is not None:
        ow, oh = resolve_output_dimensions(
            clip.aspect_ratio,
            req.output_width or clip.output_width,
            req.output_height or clip.output_height,
        )
        clip.output_width = ow
        clip.output_height = oh
    if req.split_preset is not None:
        clip.split_preset = req.split_preset
    if req.split_ratio is not None:
        clip.split_ratio = max(0.15, min(0.85, float(req.split_ratio)))
    if req.facecam_crop_json is not None:
        clip.facecam_crop_json = req.facecam_crop_json
    if req.gameplay_crop_json is not None:
        clip.gameplay_crop_json = req.gameplay_crop_json
    if req.composition_json is not None:
        clip.composition_json = req.composition_json
    if req.keyframes_json is not None:
        clip.keyframes_json = req.keyframes_json
    if req.tracking_warnings_json is not None:
        clip.tracking_warnings_json = req.tracking_warnings_json
    if req.subtitles_json is not None:
        clip.subtitles_json = normalize_subtitles_json(req.subtitles_json)
    if req.audio_json is not None:
        clip.audio_json = req.audio_json

    db.commit()
    db.refresh(clip)
    return clip


@router.delete("/clips/{clip_id}")
def delete_clip(clip_id: str, db: Session = Depends(get_db)):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    db.delete(clip)
    db.commit()
    return {"deleted": True}


@router.post("/clips/{clip_id}/detect-regions")
def detect_clip_regions(
    clip_id: str,
    req: DetectRegionsRequest,
    db: Session = Depends(get_db),
):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    proj = db.get(Project, clip.project_id)
    if not proj or not proj.file_path:
        raise HTTPException(status_code=400, detail="Project video missing")

    ts = (
        req.timestamp_sec
        if req.timestamp_sec is not None
        else (clip.start_sec + clip.end_sec) / 2.0
    )
    ts = max(0.0, min(ts, max(0.0, proj.duration_sec - 0.1)))

    settings = get_settings()
    frame_path = settings.frames_dir / proj.id / f"rep_{clip.id}_{int(ts * 100)}.jpg"
    extract_frame(proj.file_path, ts, frame_path)

    det = detect_facecam_and_gameplay(proj.file_path, clip.start_sec, clip.end_sec, sample_ts=req.timestamp_sec)
    if req.apply:
        clip.facecam_crop_json = det["facecam_crop"]
        clip.gameplay_crop_json = det["gameplay_crop"]
        db.commit()

    return {
        "frame_url": to_media_url(str(frame_path)),
        "frame_path": str(frame_path),
        "timestamp_sec": round(ts, 2),
        **det,
    }


@router.post("/clips/{clip_id}/preview-frame")
def preview_clip_composition(
    clip_id: str,
    req: PreviewFrameRequest,
    db: Session = Depends(get_db),
):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    proj = db.get(Project, clip.project_id)
    if not proj or not proj.file_path:
        raise HTTPException(status_code=400, detail="Project video missing")

    ts = (
        req.timestamp_sec
        if req.timestamp_sec is not None
        else (clip.start_sec + clip.end_sec) / 2.0
    )
    ts = max(0.0, min(ts, max(0.0, proj.duration_sec - 0.1)))

    settings = get_settings()
    out_path = settings.temp_dir / f"preview_{clip.id}_{int(ts * 100)}_{uuid.uuid4().hex[:8]}.jpg"

    _, ow, oh = render_preview_frame(
        video_path=proj.file_path,
        timestamp_sec=ts,
        src_w=proj.width,
        src_h=proj.height,
        layout=req.layout or clip.layout,
        aspect_ratio=req.aspect_ratio or clip.aspect_ratio,
        output_width=req.output_width or clip.output_width,
        output_height=req.output_height or clip.output_height,
        split_ratio=req.split_ratio if req.split_ratio is not None else clip.split_ratio,
        facecam_crop=req.facecam_crop or clip.facecam_crop_json,
        gameplay_crop=req.gameplay_crop or clip.gameplay_crop_json,
        composition=req.composition or clip.composition_json,
        out_path=out_path,
    )
    return {
        "preview_url": to_media_url(str(out_path)),
        "file_path": str(out_path),
        "width": ow,
        "height": oh,
    }


@router.post("/clips/{clip_id}/track", response_model=TaskOut)
def track_clip(clip_id: str, db: Session = Depends(get_db)):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    return submit_task(
        task_type="track_crops",
        project_id=clip.project_id,
        clip_id=clip.id,
        payload={"clip_id": clip.id},
    )


@router.post("/clips/{clip_id}/keyframes", response_model=ClipOut)
def add_keyframe(clip_id: str, req: KeyframeRequest, db: Session = Depends(get_db)):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    kfs = list(clip.keyframes_json or [])
    kfs.append({
        "id": uuid.uuid4().hex[:12],
        "time_sec": round(req.time_sec, 3),
        "target": req.target,
        "crop": req.crop,
        "interpolation": req.interpolation,
    })
    kfs.sort(key=lambda k: float(k["time_sec"]))
    clip.keyframes_json = kfs
    db.commit()
    db.refresh(clip)
    return clip


@router.delete("/clips/{clip_id}/keyframes/{kf_id}", response_model=ClipOut)
def delete_keyframe(clip_id: str, kf_id: str, db: Session = Depends(get_db)):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    clip.keyframes_json = [k for k in (clip.keyframes_json or []) if k.get("id") != kf_id]
    db.commit()
    db.refresh(clip)
    return clip


@router.post("/clips/{clip_id}/keyframes/accept-suggestions", response_model=ClipOut)
def accept_tracking_suggestions(clip_id: str, db: Session = Depends(get_db)):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    kfs = list(clip.keyframes_json or [])
    for w in clip.tracking_warnings_json or []:
        kfs.append({
            "id": uuid.uuid4().hex[:12],
            "time_sec": float(w["time_sec"]),
            "target": w.get("target", "facecam"),
            "crop": w["suggested_crop"],
            "interpolation": "linear",
        })
    kfs.sort(key=lambda k: float(k["time_sec"]))
    clip.keyframes_json = kfs
    clip.tracking_warnings_json = []
    db.commit()
    db.refresh(clip)
    return clip


@router.post("/clips/{clip_id}/subtitles/generate", response_model=ClipOut)
def generate_subtitles_endpoint(
    clip_id: str,
    max_words: int = 4,
    preset: str | None = None,
    db: Session = Depends(get_db),
):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    proj = db.get(Project, clip.project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    sub_cfg = generate_clip_subtitles(db, clip, proj, max_words_per_line=max(1, min(10, max_words)))
    if preset and preset in SUBTITLE_PRESETS:
        sub_cfg = {**sub_cfg, "preset": preset, **SUBTITLE_PRESETS[preset]}
    clip.subtitles_json = sub_cfg
    db.commit()
    db.refresh(clip)
    return clip


@router.patch("/clips/{clip_id}/subtitles", response_model=ClipOut)
def update_subtitles_endpoint(
    clip_id: str,
    req: SubtitlesUpdateRequest,
    db: Session = Depends(get_db),
):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    clip.subtitles_json = normalize_subtitles_json(req.subtitles_json)
    db.commit()
    db.refresh(clip)
    return clip


@router.post("/clips/{clip_id}/music", response_model=ClipOut)
async def upload_background_music(
    clip_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    raw_name = file.filename or "music.mp3"
    try:
        ext = validate_audio_extension(raw_name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    settings = get_settings()
    music_dir = settings.music_dir / clip.project_id
    music_dir.mkdir(parents=True, exist_ok=True)
    dest = music_dir / f"bgm_{clip.id}_{sanitize_filename(Path(raw_name).stem)}{ext}"
    async with aiofiles.open(dest, "wb") as out:
        while True:
            buf = await file.read(512 * 1024)
            if not buf:
                break
            await out.write(buf)

    audio_cfg = dict(clip.audio_json or {})
    audio_cfg["music_path"] = str(dest)
    audio_cfg["music_filename"] = sanitize_filename(raw_name)
    clip.audio_json = audio_cfg
    db.commit()
    db.refresh(clip)
    return clip


@router.delete("/clips/{clip_id}/music", response_model=ClipOut)
def delete_background_music(clip_id: str, db: Session = Depends(get_db)):
    clip = db.get(ClipProject, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    audio_cfg = dict(clip.audio_json or {})
    audio_cfg["music_path"] = None
    audio_cfg["music_filename"] = None
    clip.audio_json = audio_cfg
    db.commit()
    db.refresh(clip)
    return clip
