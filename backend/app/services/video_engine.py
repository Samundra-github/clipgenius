import math
import subprocess
import time
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import Project
from app.services.media_service import probe_video, to_media_url


def extract_frame(
    video_path: str | Path,
    timestamp_sec: float,
    out_path: str | Path,
    max_width: Optional[int] = None,
) -> Path:
    settings = get_settings()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ts = max(0.0, float(timestamp_sec))

    cmd = [
        settings.FFMPEG_BIN,
        "-y",
        "-ss",
        f"{ts:.3f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
    ]
    if max_width and max_width > 0:
        cmd.extend(["-vf", f"scale='min({int(max_width)},iw)':-2"])
    cmd.extend(["-q:v", "2", str(out)])

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
    if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg frame extraction failed: {proc.stderr[-400:]}")
    return out


def generate_filmstrip(
    video_path: str | Path,
    project_id: str,
    start_sec: float,
    end_sec: float,
    count: int = 12,
) -> List[Dict[str, Any]]:
    settings = get_settings()
    strip_dir = settings.frames_dir / project_id / "filmstrip"
    strip_dir.mkdir(parents=True, exist_ok=True)
    duration = max(0.2, end_sec - start_sec)
    n = max(2, min(24, count))
    items: List[Dict[str, Any]] = []
    for i in range(n):
        ts = start_sec + (duration * (i + 0.5) / n)
        out = strip_dir / f"thumb_{i:02d}_{int(ts * 100)}.jpg"
        if not out.exists():
            extract_frame(video_path, ts, out, max_width=240)
        items.append({"timestamp_sec": round(ts, 2), "url": to_media_url(str(out))})
    return items


def extract_audio_wav(
    video_path: str | Path,
    out_wav_path: str | Path,
    sample_rate: int = 16000,
) -> Path:
    settings = get_settings()
    out = Path(out_wav_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        settings.FFMPEG_BIN,
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError(f"Audio extraction failed: {proc.stderr[-400:]}")
    return out


def get_or_extract_project_wav(project_id: str, video_path: str | Path) -> Path:
    settings = get_settings()
    wav_path = settings.audio_dir / project_id / "source_16k.wav"
    if wav_path.exists() and wav_path.stat().st_size > 100:
        return wav_path
    return extract_audio_wav(video_path, wav_path, sample_rate=16000)


def compute_waveform(
    wav_path: str | Path,
    start_sec: float = 0.0,
    end_sec: Optional[float] = None,
    bins: int = 200,
) -> Dict[str, Any]:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        total_dur = n_frames / float(sr) if sr else 0.0
        s = max(0.0, min(start_sec, total_dur))
        e = total_dur if end_sec is None else max(s + 0.05, min(end_sec, total_dur))

        start_frame = int(s * sr)
        end_frame = int(e * sr)
        wf.setpos(min(start_frame, max(0, n_frames - 1)))
        raw = wf.readframes(max(1, end_frame - start_frame))

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    n_bins = max(16, min(1000, bins))
    if len(samples) == 0:
        return {"start_sec": s, "end_sec": e, "duration_sec": total_dur, "peaks": [0.0] * n_bins}

    splits = np.array_split(np.abs(samples), n_bins)
    peaks = [round(float(np.max(chunk)) if len(chunk) else 0.0, 4) for chunk in splits]
    max_peak = max(peaks) if peaks else 1.0
    if max_peak > 0:
        peaks = [round(p / max_peak, 4) for p in peaks]
    return {
        "start_sec": round(s, 3),
        "end_sec": round(e, 3),
        "duration_sec": round(total_dur, 3),
        "peaks": peaks,
    }


def trim_video(
    video_path: str | Path,
    start_sec: float,
    end_sec: float,
    out_path: str | Path,
    progress_cb: Optional[Callable[[int, str, str], None]] = None,
    is_cancelled: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    settings = get_settings()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.2, float(end_sec) - float(start_sec))
    meta = probe_video(video_path)
    has_audio = bool(meta.get("audio_codec"))

    cmd = [
        settings.FFMPEG_BIN,
        "-y",
        "-ss",
        f"{max(0.0, start_sec):.3f}",
        "-i",
        str(video_path),
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
    ]
    if has_audio:
        cmd.extend([
            "-af",
            "aresample=async=1:first_pts=0",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", "-progress", "pipe:1", "-nostats", str(out)])

    import threading
    stderr_lines: List[str] = []
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)

    def _drain_stderr():
        if proc.stderr:
            for sline in proc.stderr:
                stderr_lines.append(sline)

    t_err = threading.Thread(target=_drain_stderr, daemon=True)
    t_err.start()

    if proc.stdout:
        for line in proc.stdout:
            if is_cancelled and is_cancelled():
                proc.terminate()
                raise RuntimeError("Trim cancelled")
            if line.startswith("out_time_us=") and progress_cb:
                try:
                    us = int(line.split("=", 1)[1].strip())
                    pct = min(98, max(5, int((us / (duration * 1_000_000)) * 95)))
                    progress_cb(pct, "Trimming video", f"{pct}% encoded")
                except ValueError:
                    pass

    rc = proc.wait()
    t_err.join(timeout=2)
    stderr = "".join(stderr_lines)
    if rc != 0 or not out.exists():
        raise RuntimeError(f"FFmpeg trim failed: {stderr[-500:]}")

    out_meta = probe_video(out)
    return {"file_path": str(out), "url": to_media_url(str(out)), **out_meta}


def run_trim_task(
    task_id: str,
    payload: Dict[str, Any],
    progress_cb: Callable[[int, str, str], None],
    is_cancelled: Callable[[], bool],
) -> Dict[str, Any]:
    settings = get_settings()
    project_id = payload["project_id"]
    start_sec = float(payload["start_sec"])
    end_sec = float(payload["end_sec"])

    db = SessionLocal()
    try:
        proj = db.get(Project, project_id)
        if not proj or not proj.file_path:
            raise RuntimeError("Project or source video not found")
        video_path = proj.file_path
    finally:
        db.close()

    out_path = settings.exports_dir / project_id / f"trim_{int(start_sec)}_{int(end_sec)}_{task_id[:6]}.mp4"
    progress_cb(5, "Trimming video", f"Trimming {start_sec:.2f}s → {end_sec:.2f}s")
    return trim_video(video_path, start_sec, end_sec, out_path, progress_cb=progress_cb, is_cancelled=is_cancelled)


def cleanup_temp_files(max_age_hours: Optional[int] = None) -> int:
    settings = get_settings()
    hours = settings.TEMP_CLEANUP_HOURS if max_age_hours is None else max_age_hours
    cutoff = time.time() - (hours * 3600)
    removed = 0
    for p in settings.temp_dir.rglob("*"):
        if p.is_file() and p.name != ".gitkeep":
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink()
                    removed += 1
            except OSError:
                pass
    return removed
