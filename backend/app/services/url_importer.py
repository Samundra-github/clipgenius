import logging
import shutil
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


class _YdlLogger:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def debug(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        pass

    def error(self, msg: str) -> None:
        cleaned = str(msg).strip()
        if cleaned:
            self.errors.append(cleaned)


def _format_for_quality(quality: str) -> str:
    if quality == "720p":
        return "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/bv*[height<=720]+ba/b[height<=720]/b[ext=mp4]/b"
    if quality == "1080p":
        return "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/bv*[height<=1080]+ba/b[height<=1080]/b[ext=mp4]/b"
    return "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b"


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
    quality = str(payload.get("quality") or "720p")

    proj_dir = settings.uploads_dir / project_id
    proj_dir.mkdir(parents=True, exist_ok=True)

    progress_cb(5, "Inspecting URL", f"Checking video source metadata ({quality})...")

    def _hook(d):
        if is_cancelled():
            raise RuntimeError("Import cancelled by user")
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = 10 + int((downloaded / total) * 75) if total > 0 else 40
            speed = d.get("speed") or 0
            spd_str = f" @ {speed / (1024*1024):.1f} MB/s" if speed else ""
            progress_cb(min(85, pct), "Downloading video", f"Downloaded {downloaded // (1024*1024)} MB{spd_str}")
        elif status == "finished":
            progress_cb(88, "Finalizing", "Download complete, merging streams...")

    out_tmpl = str(proj_dir / "source.%(ext)s")

    def _download_with_opts(with_subs: bool):
        ydl_logger = _YdlLogger()
        ydl_opts = {
            "outtmpl": out_tmpl,
            "format": _format_for_quality(quality),
            "merge_output_format": "mp4",
            "noplaylist": True,
            "concurrent_fragment_downloads": 4,
            "writesubtitles": with_subs,
            "writeautomaticsub": with_subs,
            "subtitleslangs": ["en"],
            "subtitlesformat": "json3/vtt",
            "ignoreerrors": False,
            "logger": ydl_logger,
            "quiet": True,
            "no_warnings": True,
            "progress_hooks": [_hook],
        }
        node_bin = shutil.which("node")
        if node_bin:
            ydl_opts["js_runtimes"] = {"deno": {"path": None}, "node": {"path": node_bin}}
            ydl_opts["remote_components"] = ["ejs:github"]
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                raise RuntimeError(
                    "; ".join(ydl_logger.errors)
                    or "Could not extract video metadata from URL."
                )
            downloaded_path = Path(ydl.prepare_filename(info))
            return info, downloaded_path

    try:
        try:
            info, downloaded_path = _download_with_opts(with_subs=True)
        except Exception as sub_exc:
            sub_msg = str(sub_exc).lower()
            if "subtitle" in sub_msg or "429" in sub_msg:
                logger.warning("Retrying URL import without subtitles after error: %s", sub_exc)
                info, downloaded_path = _download_with_opts(with_subs=False)
            else:
                raise

        if not downloaded_path.exists():
            mp4_candidate = downloaded_path.with_suffix(".mp4")
            if mp4_candidate.exists():
                downloaded_path = mp4_candidate
        if not downloaded_path.exists():
            media_files = [
                p for p in proj_dir.iterdir()
                if p.is_file() and p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")
            ]
            if not media_files:
                raise RuntimeError("No media file produced by URL importer.")
            downloaded_path = media_files[0]
    except Exception as exc:
        msg = str(exc)
        lower_msg = msg.lower()
        if (
            "not a bot" in lower_msg
            or "cookies" in lower_msg
            or "sign in" in lower_msg
            or "403" in lower_msg
            or "private" in lower_msg
            or "members-only" in lower_msg
        ):
            friendly = (
                "This URL was blocked or requires sign-in on the server "
                "(YouTube frequently blocks cloud server IPs like Render). "
                "ClipGenius AI does not bypass platform access controls. "
                "Please upload the video file directly or run the backend locally."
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
