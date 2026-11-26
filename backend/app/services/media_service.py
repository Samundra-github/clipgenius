import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import get_settings

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".flv", ".ts", ".m4v"}
ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".ogg", ".m4a", ".flac"}


def sanitize_filename(name: str, fallback: str = "video.mp4") -> str:
    clean = Path(name).name.strip()
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", clean)
    clean = clean.strip("._")
    if not clean:
        return fallback
    return clean[:180]


def validate_video_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise ValueError(
            f"Unsupported video format '{ext}'. Supported: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}"
        )
    return ext


def validate_audio_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise ValueError(
            f"Unsupported audio format '{ext}'. Supported: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}"
        )
    return ext


def _parse_fps(rate_str: Optional[str]) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 3) if d > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(rate_str), 3)
    except ValueError:
        return 0.0


def probe_video(file_path: str | Path) -> Dict[str, Any]:
    settings = get_settings()
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Media file not found: {path}")

    cmd = [
        settings.FFPROBE_BIN,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr.strip()}")

    data = json.loads(proc.stdout or "{}")
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if not v_stream:
        raise ValueError("No video stream found in uploaded file.")

    duration = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    fps = _parse_fps(v_stream.get("r_frame_rate")) or _parse_fps(v_stream.get("avg_frame_rate"))
    size_bytes = int(fmt.get("size") or path.stat().st_size)

    return {
        "file_size_bytes": size_bytes,
        "duration_sec": round(duration, 3),
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "fps": fps or 30.0,
        "video_codec": v_stream.get("codec_name"),
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
        "audio_sample_rate": int(a_stream.get("sample_rate") or 0) if a_stream else 0,
        "audio_channels": int(a_stream.get("channels") or 0) if a_stream else 0,
        "audio_bitrate": int(a_stream.get("bit_rate") or 0) if a_stream else 0,
    }


@lru_cache()
def detect_hardware_encoders() -> List[str]:
    settings = get_settings()
    candidates = [
        "h264_nvenc",
        "hevc_nvenc",
        "h264_qsv",
        "hevc_qsv",
        "h264_amf",
        "hevc_amf",
        "h264_mf",
        "libx264",
        "libx265",
    ]
    working: List[str] = []
    for enc in candidates:
        try:
            proc = subprocess.run(
                [
                    settings.FFMPEG_BIN,
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc=duration=0.15:size=320x240:rate=30",
                    "-c:v",
                    enc,
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                timeout=8,
            )
            if proc.returncode == 0:
                working.append(enc)
        except Exception:
            continue
    return working


def pick_best_encoder(codec: str = "h264", use_hw_accel: bool = True) -> str:
    encoders = detect_hardware_encoders()
    if codec in ("h265", "hevc"):
        order = ["hevc_nvenc", "hevc_qsv", "hevc_amf", "libx265"] if use_hw_accel else ["libx265"]
        fallback = "libx265"
    else:
        order = (
            ["h264_nvenc", "h264_qsv", "h264_amf", "h264_mf", "libx264"]
            if use_hw_accel
            else ["libx264"]
        )
        fallback = "libx264"
    for enc in order:
        if enc in encoders:
            return enc
    return fallback


def get_storage_usage_bytes() -> int:
    settings = get_settings()
    total = 0
    for p in settings.storage_path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def is_path_within_storage(target_path: str | Path) -> bool:
    settings = get_settings()
    try:
        resolved = Path(target_path).resolve()
        storage = settings.storage_path.resolve()
        return resolved == storage or storage in resolved.parents
    except Exception:
        return False


def to_media_url(file_path: Optional[str]) -> Optional[str]:
    if not file_path:
        return None
    settings = get_settings()
    try:
        rel = Path(file_path).resolve().relative_to(settings.storage_path.resolve())
        return f"/api/media/file?path={rel.as_posix()}"
    except Exception:
        return None
