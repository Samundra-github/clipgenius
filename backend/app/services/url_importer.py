import logging
from pathlib import Path
from typing import Callable, Dict, Any
from urllib.parse import urlparse

from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import Project
from app.services.media_service import probe_video, sanitize_filename

logger = logging.getLogger("clipgenius.url_importer")


def validate_import_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must be a valid http:// or https:// address.")
    return url.strip()


def run_url_import_task(
    task_id: str,
    payload: Dict[str, Any],
    progress_cb: Callable[[int, str, str], None],
    is_cancelled: Callable[[], bool],
) -> Dict[str, Any]:
    import yt_dlp

    settings = get_settings()
    project_id = payload["project_id"]
    url = validate_import_url(payload["url"])

    proj_dir = settings.uploads_dir / project_id
    proj_dir.mkdir(parents=True, exist_ok=True)

    progress_cb(5, "Inspecting URL", "Checking video source metadata...")

    def _hook(d):
        if is_cancelled():
            raise RuntimeError("Import cancelled by user")
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = 10 + int((downloaded / total) * 75) if total > 0 else 40
            progress_cb(min(85, pct), "Downloading video", f"Downloaded {downloaded // (1024*1024)} MB")
        elif status == "finished":
            progress_cb(88, "Finalizing", "Download complete, probing metadata...")

    out_tmpl = str(proj_dir / "source.%(ext)s")
    ydl_opts = {
        "outtmpl": out_tmpl,
        "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [_hook],
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            downloaded_path = Path(ydl.prepare_filename(info))
            if not downloaded_path.exists():
                mp4_candidate = downloaded_path.with_suffix(".mp4")
                if mp4_candidate.exists():
                    downloaded_path = mp4_candidate
            if not downloaded_path.exists():
                files = [p for p in proj_dir.iterdir() if p.is_file()]
                if not files:
                    raise RuntimeError("No media file produced by URL importer.")
                downloaded_path = files[0]
    except Exception as exc:
        msg = str(exc)
        if "Sign in" in msg or "403" in msg or "Private" in msg or "members-only" in msg.lower():
            friendly = (
                "This URL requires authentication or is restricted by the platform. "
                "ClipGenius AI does not bypass platform access controls. Please download or upload an authorized local file."
            )
        elif "Unsupported URL" in msg:
            friendly = "Unsupported video URL. Please verify the link or upload the local video file directly."
        else:
            friendly = f"Could not import URL: {msg}"

        db = SessionLocal()
        try:
            proj = db.get(Project, project_id)
            if proj:
                proj.status = "error"
                proj.error_message = friendly
                db.commit()
        finally:
            db.close()
        raise RuntimeError(friendly) from exc

    progress_cb(92, "Analyzing media", "Running FFprobe metadata extraction...")
    meta = probe_video(downloaded_path)
    title = sanitize_filename(str((info or {}).get("title") or downloaded_path.name), "imported.mp4")

    db = SessionLocal()
    try:
        proj = db.get(Project, project_id)
        if proj:
            if proj.name.startswith("Import ") and info and info.get("title"):
                proj.name = str(info["title"])[:200]
            proj.file_path = str(downloaded_path)
            proj.original_filename = title
            proj.file_size_bytes = meta["file_size_bytes"]
            proj.duration_sec = meta["duration_sec"]
            proj.width = meta["width"]
            proj.height = meta["height"]
            proj.fps = meta["fps"]
            proj.video_codec = meta["video_codec"]
            proj.audio_codec = meta["audio_codec"]
            proj.audio_sample_rate = meta["audio_sample_rate"]
            proj.audio_channels = meta["audio_channels"]
            proj.audio_bitrate = meta["audio_bitrate"]
            proj.status = "ready"
            proj.error_message = None
            db.commit()
    finally:
        db.close()

    return {"project_id": project_id, "file_path": str(downloaded_path), **meta}
