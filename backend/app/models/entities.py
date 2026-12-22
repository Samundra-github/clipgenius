import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return uuid.uuid4().hex


def default_facecam_crop() -> Dict[str, Any]:
    return {"x": 0.02, "y": 0.04, "w": 0.24, "h": 0.28, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0}


def default_gameplay_crop() -> Dict[str, Any]:
    return {"x": 0.20, "y": 0.0, "w": 0.60, "h": 1.0, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0}


def default_composition() -> Dict[str, Any]:
    return {
        "spacing": 0,
        "padding": 0,
        "bg_color": "#09090b",
        "bg_blur": 0,
        "border_radius": 0,
        "border_thickness": 0,
        "border_color": "#7c3aed",
        "facecam_fit": "cover",
        "gameplay_fit": "cover",
        "overlay_box": {"x": 0.62, "y": 0.04, "w": 0.34, "h": 0.22},
        "custom_boxes": {
            "facecam": {"x": 0.0, "y": 0.0, "w": 1.0, "h": 0.38},
            "gameplay": {"x": 0.0, "y": 0.38, "w": 1.0, "h": 0.62},
        },
    }


def default_subtitles() -> Dict[str, Any]:
    return {
        "enabled": True,
        "preset": "gaming",
        "font_family": "Arial",
        "font_size": 58,
        "primary_color": "#FFFFFF",
        "highlight_color": "#FACC15",
        "outline_color": "#000000",
        "outline_width": 4,
        "shadow_depth": 2,
        "bg_enabled": False,
        "bg_color": "#000000",
        "bg_opacity": 0.65,
        "position_y": 0.72,
        "safe_area": True,
        "animation": "pop",
        "word_highlight": True,
        "segments": [],
    }


def default_audio() -> Dict[str, Any]:
    return {
        "original_volume": 1.0,
        "muted": False,
        "fade_in_sec": 0.0,
        "fade_out_sec": 0.0,
        "noise_reduction": False,
        "sync_offset_ms": 0,
        "music_path": None,
        "music_filename": None,
        "music_volume": 0.25,
    }


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    google_sub: Mapped[Optional[str]] = mapped_column(String(128), unique=True, index=True, nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    auth_provider: Mapped[str] = mapped_column(String(32), default="google")
    plan: Mapped[str] = mapped_column(String(32), default="free")
    paid_credits: Mapped[int] = mapped_column(Integer, default=0)
    free_exports_used: Mapped[int] = mapped_column(Integer, default=0)
    daily_free_used_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    daily_free_used_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class CreditPurchase(Base):
    __tablename__ = "credit_purchases"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    pack_id: Mapped[str] = mapped_column(String(32), nullable=False)
    credits: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="usd")
    stripe_session_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    user_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="upload")
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    original_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    fps: Mapped[float] = mapped_column(Float, default=0.0)
    video_codec: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    audio_codec: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    audio_sample_rate: Mapped[int] = mapped_column(Integer, default=0)
    audio_channels: Mapped[int] = mapped_column(Integer, default=0)
    audio_bitrate: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="created")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    analysis_provider: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    transcript_segments: Mapped[List["TranscriptSegment"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    highlights: Mapped[List["Highlight"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    clips: Mapped[List["ClipProject"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    exports: Mapped[List["ExportRecord"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    start_sec: Mapped[float] = mapped_column(Float, nullable=False)
    end_sec: Mapped[float] = mapped_column(Float, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    words_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    audio_energy: Mapped[float] = mapped_column(Float, default=0.0)
    speech_rate: Mapped[float] = mapped_column(Float, default=0.0)

    project: Mapped["Project"] = relationship(back_populates="transcript_segments")


class Highlight(Base):
    __tablename__ = "highlights"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    start_sec: Mapped[float] = mapped_column(Float, nullable=False)
    end_sec: Mapped[float] = mapped_column(Float, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False)
    ai_score: Mapped[float] = mapped_column(Float, default=0.0)
    score_breakdown_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    transcript_preview: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    thumbnail_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="ai")
    selected: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="highlights")


class ClipProject(Base):
    __tablename__ = "clip_projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    highlight_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("highlights.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    start_sec: Mapped[float] = mapped_column(Float, nullable=False)
    end_sec: Mapped[float] = mapped_column(Float, nullable=False)
    layout: Mapped[str] = mapped_column(String(64), default="facecam_top_gameplay_bottom")
    aspect_ratio: Mapped[str] = mapped_column(String(32), default="9:16")
    output_width: Mapped[int] = mapped_column(Integer, default=1080)
    output_height: Mapped[int] = mapped_column(Integer, default=1920)
    split_preset: Mapped[str] = mapped_column(String(32), default="40/60")
    split_ratio: Mapped[float] = mapped_column(Float, default=0.40)

    facecam_crop_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_facecam_crop)
    gameplay_crop_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_gameplay_crop)
    composition_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_composition)
    keyframes_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    tracking_warnings_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    subtitles_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_subtitles)
    audio_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_audio)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="clips")
    exports: Mapped[List["ExportRecord"]] = relationship(
        back_populates="clip", cascade="all, delete-orphan"
    )


class ExportRecord(Base):
    __tablename__ = "exports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    clip_id: Mapped[str] = mapped_column(ForeignKey("clip_projects.id", ondelete="CASCADE"), index=True)
    preset: Mapped[str] = mapped_column(String(32), default="standard")
    resolution: Mapped[str] = mapped_column(String(32), default="1080x1920")
    width: Mapped[int] = mapped_column(Integer, default=1080)
    height: Mapped[int] = mapped_column(Integer, default=1920)
    fps: Mapped[float] = mapped_column(Float, default=30.0)
    bitrate: Mapped[str] = mapped_column(String(32), default="8M")
    codec: Mapped[str] = mapped_column(String(32), default="h264")
    hw_accel_used: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="exports")
    clip: Mapped["ClipProject"] = relationship(back_populates="exports")


class BackgroundTask(Base):
    __tablename__ = "background_tasks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    project_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    clip_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("clip_projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    stage: Mapped[str] = mapped_column(String(128), default="Queued")
    message: Mapped[str] = mapped_column(Text, default="")
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    result_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class TemplateRecord(Base):
    __tablename__ = "templates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    layout: Mapped[str] = mapped_column(String(64), default="facecam_top_gameplay_bottom")
    aspect_ratio: Mapped[str] = mapped_column(String(32), default="9:16")
    split_preset: Mapped[str] = mapped_column(String(32), default="40/60")
    split_ratio: Mapped[float] = mapped_column(Float, default=0.40)
    composition_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_composition)
    subtitle_preset: Mapped[str] = mapped_column(String(32), default="gaming")
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
