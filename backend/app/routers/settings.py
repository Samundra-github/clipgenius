from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import AppSetting
from app.schemas import SettingsOut, SettingsUpdateRequest
from app.services.media_service import detect_hardware_encoders

router = APIRouter(prefix="/api/settings", tags=["settings"])

SETTINGS_KEY = "preferences"


def _load_prefs(db: Session) -> dict:
    settings = get_settings()
    defaults = {
        "whisper_model": settings.WHISPER_MODEL,
        "prefer_hw_accel": settings.PREFER_HW_ACCEL,
        "default_export_preset": "standard",
        "ai_llm_provider": settings.AI_LLM_PROVIDER,
    }
    row = db.get(AppSetting, SETTINGS_KEY)
    if row and isinstance(row.value_json, dict):
        defaults.update(row.value_json)
    return defaults


@router.get("", response_model=SettingsOut)
def get_app_settings(db: Session = Depends(get_db)):
    settings = get_settings()
    prefs = _load_prefs(db)
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    return SettingsOut(
        whisper_model=prefs["whisper_model"],
        prefer_hw_accel=bool(prefs["prefer_hw_accel"]),
        default_export_preset=prefs["default_export_preset"],
        ai_llm_provider=prefs["ai_llm_provider"],
        max_upload_mb=settings.MAX_UPLOAD_MB,
        configured_providers={
            "openai": bool(settings.OPENAI_API_KEY),
            "gemini": bool(settings.GEMINI_API_KEY),
            "anthropic": bool(settings.ANTHROPIC_API_KEY),
            "ollama": bool(settings.OLLAMA_HOST),
        },
        detected_encoders=detect_hardware_encoders(),
        worker_backend=settings.WORKER_BACKEND,
        database_dialect=dialect,
    )


@router.patch("", response_model=SettingsOut)
def update_app_settings(req: SettingsUpdateRequest, db: Session = Depends(get_db)):
    prefs = _load_prefs(db)
    if req.whisper_model is not None:
        prefs["whisper_model"] = req.whisper_model
    if req.prefer_hw_accel is not None:
        prefs["prefer_hw_accel"] = req.prefer_hw_accel
    if req.default_export_preset is not None:
        prefs["default_export_preset"] = req.default_export_preset
    if req.ai_llm_provider is not None:
        prefs["ai_llm_provider"] = req.ai_llm_provider

    row = db.get(AppSetting, SETTINGS_KEY)
    if row:
        row.value_json = prefs
    else:
        db.add(AppSetting(key=SETTINGS_KEY, value_json=prefs))
    db.commit()
    return get_app_settings(db)
