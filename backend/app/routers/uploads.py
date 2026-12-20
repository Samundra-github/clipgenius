import json
import mimetypes
import shutil
import uuid
from pathlib import Path
from typing import Optional

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import Project, User
from app.routers.projects import serialize_project
from app.services.auth_service import get_current_user_optional
from app.schemas import (
    ChunkUploadInitRequest,
    ChunkUploadInitResponse,
    ImportUrlRequest,
    ProjectOut,
    TaskOut,
)
from app.services.media_service import (
    is_path_within_storage,
    probe_video,
    sanitize_filename,
    validate_video_extension,
)
from app.services.url_importer import validate_import_url
from app.workers.dispatcher import submit_task

router = APIRouter(prefix="/api", tags=["uploads-and-media"])


@router.post("/uploads/init", response_model=ChunkUploadInitResponse)
def init_chunk_upload(
    req: ChunkUploadInitRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    settings = get_settings()
    try:
        validate_video_extension(req.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if settings.MAX_UPLOAD_MB > 0:
        max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
        if req.total_size > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File size exceeds configured MAX_UPLOAD_MB ({settings.MAX_UPLOAD_MB} MB).",
            )

    if req.project_id:
        proj = db.get(Project, req.project_id)
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        proj.status = "uploading"
    else:
        clean_title = req.project_name.strip() if req.project_name else Path(req.filename).stem
        proj = Project(
            user_id=current_user.id if current_user else None,
            name=clean_title[:200] or "Untitled Project",
            source_type="upload",
            original_filename=sanitize_filename(req.filename),
            file_size_bytes=req.total_size,
            status="uploading",
        )
        db.add(proj)
    db.commit()
    db.refresh(proj)

    upload_id = uuid.uuid4().hex
    stage_dir = settings.temp_dir / f"upload_{upload_id}"
    stage_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "upload_id": upload_id,
        "project_id": proj.id,
        "filename": sanitize_filename(req.filename),
        "total_size": req.total_size,
        "total_chunks": req.total_chunks,
    }
    (stage_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    return ChunkUploadInitResponse(
        upload_id=upload_id,
        project_id=proj.id,
        chunk_size_mb=settings.CHUNK_SIZE_MB,
    )


@router.put("/uploads/{upload_id}/chunk")
async def upload_chunk(
    upload_id: str,
    index: int = Query(..., ge=0),
    file: UploadFile = File(...),
):
    settings = get_settings()
    stage_dir = settings.temp_dir / f"upload_{sanitize_filename(upload_id)}"
    if not stage_dir.exists():
        raise HTTPException(status_code=404, detail="Upload session not found")

    chunk_path = stage_dir / f"chunk_{index:06d}.part"
    written = 0
    async with aiofiles.open(chunk_path, "wb") as out:
        while True:
            buf = await file.read(4 * 1024 * 1024)
            if not buf:
                break
            await out.write(buf)
            written += len(buf)
    return {"upload_id": upload_id, "index": index, "bytes": written}


@router.post("/uploads/{upload_id}/complete", response_model=ProjectOut)
def complete_chunk_upload(upload_id: str, db: Session = Depends(get_db)):
    settings = get_settings()
    stage_dir = settings.temp_dir / f"upload_{sanitize_filename(upload_id)}"
    meta_file = stage_dir / "meta.json"
    if not meta_file.exists():
        raise HTTPException(status_code=404, detail="Upload session not found")

    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    project_id = meta["project_id"]
    total_chunks = int(meta["total_chunks"])
    filename = meta["filename"]

    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    proj_dir = settings.uploads_dir / project_id
    proj_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower() or ".mp4"
    dest_path = proj_dir / f"source{ext}"

    try:
        with open(dest_path, "wb") as out_f:
            for i in range(total_chunks):
                part = stage_dir / f"chunk_{i:06d}.part"
                if not part.exists():
                    raise HTTPException(status_code=400, detail=f"Missing upload chunk {i}")
                with open(part, "rb") as in_f:
                    shutil.copyfileobj(in_f, out_f, length=4 * 1024 * 1024)

        probe = probe_video(dest_path)
    except HTTPException:
        raise
    except Exception as exc:
        proj.status = "error"
        proj.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=400, detail=f"Invalid media file: {exc}")
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)

    proj.file_path = str(dest_path)
    proj.original_filename = filename
    proj.file_size_bytes = probe["file_size_bytes"]
    proj.duration_sec = probe["duration_sec"]
    proj.width = probe["width"]
    proj.height = probe["height"]
    proj.fps = probe["fps"]
    proj.video_codec = probe["video_codec"]
    proj.audio_codec = probe["audio_codec"]
    proj.audio_sample_rate = probe["audio_sample_rate"]
    proj.audio_channels = probe["audio_channels"]
    proj.audio_bitrate = probe["audio_bitrate"]
    proj.status = "ready"
    proj.error_message = None
    db.commit()
    db.refresh(proj)
    return serialize_project(db, proj)


@router.post("/projects/{project_id}/upload", response_model=ProjectOut)
async def direct_upload(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    raw_name = file.filename or "upload.mp4"
    try:
        ext = validate_video_extension(raw_name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    proj_dir = settings.uploads_dir / project_id
    proj_dir.mkdir(parents=True, exist_ok=True)
    dest_path = proj_dir / f"source{ext}"

    total_written = 0
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024 if settings.MAX_UPLOAD_MB > 0 else 0
    async with aiofiles.open(dest_path, "wb") as out:
        while True:
            buf = await file.read(4 * 1024 * 1024)
            if not buf:
                break
            total_written += len(buf)
            if max_bytes > 0 and total_written > max_bytes:
                raise HTTPException(status_code=413, detail="Uploaded file exceeds limit.")
            await out.write(buf)

    try:
        probe = probe_video(dest_path)
    except Exception as exc:
        proj.status = "error"
        proj.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=400, detail=f"FFprobe failed on uploaded file: {exc}")

    proj.file_path = str(dest_path)
    proj.original_filename = sanitize_filename(raw_name)
    proj.file_size_bytes = probe["file_size_bytes"]
    proj.duration_sec = probe["duration_sec"]
    proj.width = probe["width"]
    proj.height = probe["height"]
    proj.fps = probe["fps"]
    proj.video_codec = probe["video_codec"]
    proj.audio_codec = probe["audio_codec"]
    proj.audio_sample_rate = probe["audio_sample_rate"]
    proj.audio_channels = probe["audio_channels"]
    proj.audio_bitrate = probe["audio_bitrate"]
    proj.status = "ready"
    proj.error_message = None
    db.commit()
    db.refresh(proj)
    return serialize_project(db, proj)


@router.post("/projects/import-url")
def import_video_url(
    req: ImportUrlRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    try:
        valid_url = validate_import_url(req.url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    proj = Project(
        user_id=current_user.id if current_user else None,
        name=(req.name or f"Import {valid_url[:40]}").strip(),
        source_type="url",
        source_url=valid_url,
        status="importing",
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)

    task = submit_task(
        task_type="import_url",
        project_id=proj.id,
        payload={"project_id": proj.id, "url": valid_url, "quality": req.quality},
    )
    return {
        "project": serialize_project(db, proj),
        "task": TaskOut.model_validate(task),
    }


def _stream_file_range(file_path: Path, request: Request, content_type: Optional[str] = None):
    file_size = file_path.stat().st_size
    mime = content_type or mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(path=str(file_path), media_type=mime)

    try:
        units, rng = range_header.split("=", 1)
        if units.strip().lower() != "bytes":
            raise ValueError()
        start_s, end_s = rng.split("-", 1)
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else file_size - 1
    except Exception:
        raise HTTPException(status_code=416, detail="Invalid Range header")

    end = min(end, file_size - 1)
    if start > end or start >= file_size:
        raise HTTPException(status_code=416, detail="Requested range not satisfiable")

    chunk_len = (end - start) + 1

    def iter_bytes():
        with open(file_path, "rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                data = f.read(min(1024 * 1024, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_len),
    }
    return StreamingResponse(iter_bytes(), status_code=206, media_type=mime, headers=headers)


@router.get("/media/video/{project_id}")
def stream_project_video(project_id: str, request: Request, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj or not proj.file_path:
        raise HTTPException(status_code=404, detail="Project video not found")
    fp = Path(proj.file_path)
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Source video file missing on disk")
    return _stream_file_range(fp, request)


@router.get("/media/file")
def serve_storage_file(path: str = Query(...)):
    settings = get_settings()
    candidate = (settings.storage_path / path).resolve()
    if not is_path_within_storage(candidate):
        raise HTTPException(status_code=403, detail="Access denied outside storage directory")
    if not candidate.exists() or not candidate.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    mime = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
    return FileResponse(path=str(candidate), media_type=mime)
