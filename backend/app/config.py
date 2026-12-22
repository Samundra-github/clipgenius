from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]  # clipgenius/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "ClipGenius AI"
    HOST: str = "127.0.0.1"
    PORT: int = 8010
    DEBUG: bool = False
    CORS_ORIGINS: str = "http://127.0.0.1:3000,http://localhost:3000"
    SECRET_KEY: str = ""
    JWT_EXPIRE_HOURS: int = 168
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    FRONTEND_URL: str = "https://clipforgenius.netlify.app"
    GOOGLE_CLIENT_ID: str = ""
    REQUIRE_GOOGLE_VERIFICATION: bool = True

    STORAGE_DIR: str = str(BASE_DIR / "storage")
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'storage' / 'clipgenius.db').as_posix()}"

    WORKER_BACKEND: str = "local"  # "local" or "celery"
    MAX_LOCAL_WORKERS: int = 2
    REDIS_URL: str = "redis://localhost:6379/0"

    MAX_UPLOAD_MB: int = 102400  # 100 GB default (set 0 for unlimited)
    CHUNK_SIZE_MB: int = 64
    TEMP_CLEANUP_HOURS: int = 24

    FFMPEG_BIN: str = "ffmpeg"
    FFPROBE_BIN: str = "ffprobe"
    PREFER_HW_ACCEL: bool = True

    WHISPER_MODEL: str = "tiny"
    WHISPER_DEVICE: str = "cpu"

    AI_LLM_PROVIDER: str = "auto"  # auto, local, openai, gemini, anthropic, ollama
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-3-5-haiku-latest"
    OLLAMA_HOST: str = ""
    OLLAMA_MODEL: str = "llama3.1"

    @property
    def storage_path(self) -> Path:
        return Path(self.STORAGE_DIR).resolve()

    @property
    def uploads_dir(self) -> Path:
        return self.storage_path / "uploads"

    @property
    def frames_dir(self) -> Path:
        return self.storage_path / "frames"

    @property
    def audio_dir(self) -> Path:
        return self.storage_path / "audio"

    @property
    def exports_dir(self) -> Path:
        return self.storage_path / "exports"

    @property
    def music_dir(self) -> Path:
        return self.storage_path / "music"

    @property
    def temp_dir(self) -> Path:
        return self.storage_path / "temp"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def ensure_storage_dirs(self) -> None:
        for d in (
            self.storage_path,
            self.uploads_dir,
            self.frames_dir,
            self.audio_dir,
            self.exports_dir,
            self.music_dir,
            self.temp_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache()
def get_settings() -> Settings:
    s = Settings()
    s.ensure_storage_dirs()
    return s
