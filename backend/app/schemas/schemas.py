from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    source_type: str = "upload"
    source_url: Optional[str] = None


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)


class ProjectOut(BaseModel):
    id: str
    name: str
    source_type: str
    source_url: Optional[str] = None
    file_path: Optional[str] = None
    original_filename: Optional[str] = None
    file_size_bytes: int = 0
    duration_sec: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: Optional[str] = None
    audio_codec: Optional[str] = None
    audio_sample_rate: int = 0
    audio_channels: int = 0
    audio_bitrate: int = 0
    status: str
    error_message: Optional[str] = None
    analysis_provider: Optional[str] = None
    highlight_count: int = 0
    clip_count: int = 0
    export_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ImportUrlRequest(BaseModel):
    url: str = Field(..., min_length=8)
    name: Optional[str] = None
    quality: str = Field("720p", pattern="^(720p|1080p|best)$")


class ChunkUploadInitRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    total_size: int = Field(..., ge=1)
    total_chunks: int = Field(..., ge=1)
    project_name: Optional[str] = None
    project_id: Optional[str] = None


class ChunkUploadInitResponse(BaseModel):
    upload_id: str
    project_id: str
    chunk_size_mb: int


class TaskOut(BaseModel):
    id: str
    task_type: str
    project_id: Optional[str] = None
    clip_id: Optional[str] = None
    status: str
    progress: int
    stage: str
    message: str
    result_json: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TranscriptSegmentOut(BaseModel):
    id: str
    project_id: str
    start_sec: float
    end_sec: float
    text: str
    words_json: List[Dict[str, Any]] = Field(default_factory=list)
    audio_energy: float = 0.0
    speech_rate: float = 0.0

    model_config = {"from_attributes": True}


class AnalyzeRequest(BaseModel):
    target_duration: float = Field(45.0, ge=10.0, le=180.0)
    max_highlights: int = Field(8, ge=1, le=25)
    whisper_model: Optional[str] = None
    full_transcribe: bool = False


class HighlightCreateRequest(BaseModel):
    start_sec: float = Field(..., ge=0.0)
    end_sec: float = Field(..., gt=0.0)
    title: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    reason: str = "Manual user highlight"


class HighlightUpdateRequest(BaseModel):
    start_sec: Optional[float] = Field(None, ge=0.0)
    end_sec: Optional[float] = Field(None, gt=0.0)
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    selected: Optional[bool] = None


class HighlightOut(BaseModel):
    id: str
    project_id: str
    start_sec: float
    end_sec: float
    duration_sec: float
    ai_score: float
    score_breakdown_json: Dict[str, Any] = Field(default_factory=dict)
    title: str
    description: str
    transcript_preview: str
    reason: str
    thumbnail_path: Optional[str] = None
    thumbnail_url: Optional[str] = None
    source: str
    selected: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ClipCreateRequest(BaseModel):
    highlight_id: Optional[str] = None
    name: Optional[str] = None
    start_sec: Optional[float] = None
    end_sec: Optional[float] = None
    layout: str = "facecam_top_gameplay_bottom"
    aspect_ratio: str = "9:16"
    output_width: int = 1080
    output_height: int = 1920
    split_preset: str = "40/60"
    split_ratio: float = 0.40


class ClipUpdateRequest(BaseModel):
    name: Optional[str] = None
    start_sec: Optional[float] = None
    end_sec: Optional[float] = None
    layout: Optional[str] = None
    aspect_ratio: Optional[str] = None
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    split_preset: Optional[str] = None
    split_ratio: Optional[float] = None
    facecam_crop_json: Optional[Dict[str, Any]] = None
    gameplay_crop_json: Optional[Dict[str, Any]] = None
    composition_json: Optional[Dict[str, Any]] = None
    keyframes_json: Optional[List[Dict[str, Any]]] = None
    tracking_warnings_json: Optional[List[Dict[str, Any]]] = None
    subtitles_json: Optional[Dict[str, Any]] = None
    audio_json: Optional[Dict[str, Any]] = None


class ClipOut(BaseModel):
    id: str
    project_id: str
    highlight_id: Optional[str] = None
    name: str
    start_sec: float
    end_sec: float
    layout: str
    aspect_ratio: str
    output_width: int
    output_height: int
    split_preset: str
    split_ratio: float
    facecam_crop_json: Dict[str, Any]
    gameplay_crop_json: Dict[str, Any]
    composition_json: Dict[str, Any]
    keyframes_json: List[Dict[str, Any]]
    tracking_warnings_json: List[Dict[str, Any]]
    subtitles_json: Dict[str, Any]
    audio_json: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DetectRegionsRequest(BaseModel):
    timestamp_sec: Optional[float] = None
    apply: bool = False


class PreviewFrameRequest(BaseModel):
    timestamp_sec: Optional[float] = None
    layout: Optional[str] = None
    aspect_ratio: Optional[str] = None
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    split_ratio: Optional[float] = None
    facecam_crop: Optional[Dict[str, Any]] = None
    gameplay_crop: Optional[Dict[str, Any]] = None
    composition: Optional[Dict[str, Any]] = None


class KeyframeRequest(BaseModel):
    time_sec: float = Field(..., ge=0.0)
    target: str = Field(..., pattern="^(facecam|gameplay)$")
    crop: Dict[str, Any]
    interpolation: str = Field("linear", pattern="^(linear|hold)$")


class SubtitlesUpdateRequest(BaseModel):
    subtitles_json: Dict[str, Any]


class ExportRequest(BaseModel):
    preset: str = "standard"  # standard, high, ultra, custom
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
    bitrate: Optional[str] = None
    codec: str = "h264"
    use_hw_accel: Optional[bool] = None


class ExportOut(BaseModel):
    id: str
    project_id: str
    clip_id: str
    preset: str
    resolution: str
    width: int
    height: int
    fps: float
    bitrate: str
    codec: str
    hw_accel_used: Optional[str] = None
    file_path: Optional[str] = None
    file_size_bytes: int = 0
    duration_sec: float = 0.0
    status: str
    error_message: Optional[str] = None
    download_url: Optional[str] = None
    stream_url: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TemplateCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    layout: str = "facecam_top_gameplay_bottom"
    aspect_ratio: str = "9:16"
    split_preset: str = "40/60"
    split_ratio: float = 0.40
    composition_json: Dict[str, Any] = Field(default_factory=dict)
    subtitle_preset: str = "gaming"


class TemplateOut(BaseModel):
    id: str
    name: str
    description: str
    layout: str
    aspect_ratio: str
    split_preset: str
    split_ratio: float
    composition_json: Dict[str, Any]
    subtitle_preset: str
    is_builtin: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class FrameExtractRequest(BaseModel):
    timestamp_sec: float = Field(0.0, ge=0.0)
    max_width: Optional[int] = None


class TrimRequest(BaseModel):
    start_sec: float = Field(..., ge=0.0)
    end_sec: float = Field(..., gt=0.0)


class SettingsOut(BaseModel):
    whisper_model: str
    prefer_hw_accel: bool
    default_export_preset: str
    ai_llm_provider: str
    max_upload_mb: int
    configured_providers: Dict[str, bool]
    detected_encoders: List[str]
    worker_backend: str
    database_dialect: str


class SettingsUpdateRequest(BaseModel):
    whisper_model: Optional[str] = None
    prefer_hw_accel: Optional[bool] = None
    default_export_preset: Optional[str] = None
    ai_llm_provider: Optional[str] = None


class DashboardStatsOut(BaseModel):
    total_projects: int
    total_highlights: int
    total_clips: int
    total_exports: int
    active_tasks: int
    storage_used_bytes: int
    recent_projects: List[ProjectOut]
    recent_exports: List[ExportOut]
    active_task_list: List[TaskOut]
