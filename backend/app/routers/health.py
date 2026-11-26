import subprocess
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.services.media_service import detect_hardware_encoders, get_storage_usage_bytes

router = APIRouter(prefix="/api", tags=["health"])


def _ffmpeg_version(bin_name: str) -> str:
    try:
        proc = subprocess.run([bin_name, "-version"], capture_output=True, text=True, timeout=5)
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout.splitlines()[0].strip()
    except Exception:
        pass
    return "unavailable"


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "database_dialect": dialect,
        "worker_backend": settings.WORKER_BACKEND,
        "ffmpeg": _ffmpeg_version(settings.FFMPEG_BIN),
        "ffprobe": _ffmpeg_version(settings.FFPROBE_BIN),
        "hardware_encoders": detect_hardware_encoders(),
        "storage_used_bytes": get_storage_usage_bytes(),
    }
