export interface Project {
  id: string;
  name: string;
  source_type: string;
  source_url?: string | null;
  file_path?: string | null;
  original_filename?: string | null;
  file_size_bytes: number;
  duration_sec: number;
  width: number;
  height: number;
  fps: number;
  video_codec?: string | null;
  audio_codec?: string | null;
  audio_sample_rate: number;
  audio_channels: number;
  audio_bitrate: number;
  status: string;
  error_message?: string | null;
  analysis_provider?: string | null;
  highlight_count: number;
  clip_count: number;
  export_count: number;
  created_at: string;
  updated_at: string;
}

export interface BackgroundTask {
  id: string;
  task_type: string;
  project_id?: string | null;
  clip_id?: string | null;
  status: string;
  progress: number;
  stage: string;
  message: string;
  result_json?: Record<string, unknown> | null;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CropBox {
  x: number;
  y: number;
  w: number;
  h: number;
  zoom: number;
  pan_x: number;
  pan_y: number;
}

export interface Keyframe {
  id: string;
  time_sec: number;
  target: "facecam" | "gameplay";
  crop: CropBox;
  interpolation: "linear" | "hold";
}

export interface TrackingWarning {
  time_sec: number;
  target: "facecam" | "gameplay";
  confidence: number;
  message: string;
  suggested_crop: CropBox;
}

export interface SubtitleWord {
  word: string;
  start: number;
  end: number;
}

export interface SubtitleSegment {
  id: string;
  start: number;
  end: number;
  text: string;
  words: SubtitleWord[];
}

export interface SubtitlesConfig {
  enabled: boolean;
  preset: string;
  font_family: string;
  font_size: number;
  primary_color: string;
  highlight_color: string;
  outline_color: string;
  outline_width: number;
  shadow_depth: number;
  bg_enabled: boolean;
  bg_color: string;
  bg_opacity: number;
  position_y: number;
  safe_area: boolean;
  animation: string;
  word_highlight: boolean;
  segments: SubtitleSegment[];
}

export interface AudioConfig {
  original_volume: number;
  muted: boolean;
  fade_in_sec: number;
  fade_out_sec: number;
  noise_reduction: boolean;
  sync_offset_ms: number;
  music_path?: string | null;
  music_filename?: string | null;
  music_volume: number;
}

export interface CompositionConfig {
  spacing: number;
  padding: number;
  bg_color: string;
  bg_blur: number;
  border_radius: number;
  border_thickness: number;
  border_color: string;
  facecam_fit: "cover" | "contain";
  gameplay_fit: "cover" | "contain";
  overlay_box: { x: number; y: number; w: number; h: number };
  custom_boxes: {
    facecam: { x: number; y: number; w: number; h: number };
    gameplay: { x: number; y: number; w: number; h: number };
  };
}

export interface Highlight {
  id: string;
  project_id: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  ai_score: number;
  score_breakdown_json: Record<string, number>;
  title: string;
  description: string;
  transcript_preview: string;
  reason: string;
  thumbnail_path?: string | null;
  thumbnail_url?: string | null;
  source: string;
  selected: boolean;
  created_at: string;
}

export interface ClipProject {
  id: string;
  project_id: string;
  highlight_id?: string | null;
  name: string;
  start_sec: number;
  end_sec: number;
  layout: string;
  aspect_ratio: string;
  output_width: number;
  output_height: number;
  split_preset: string;
  split_ratio: number;
  facecam_crop_json: CropBox;
  gameplay_crop_json: CropBox;
  composition_json: CompositionConfig;
  keyframes_json: Keyframe[];
  tracking_warnings_json: TrackingWarning[];
  subtitles_json: SubtitlesConfig;
  audio_json: AudioConfig;
  created_at: string;
  updated_at: string;
}

export interface ExportRecord {
  id: string;
  project_id: string;
  clip_id: string;
  preset: string;
  resolution: string;
  width: number;
  height: number;
  fps: number;
  bitrate: string;
  codec: string;
  hw_accel_used?: string | null;
  file_path?: string | null;
  file_size_bytes: number;
  duration_sec: number;
  status: string;
  error_message?: string | null;
  download_url?: string | null;
  stream_url?: string | null;
  created_at: string;
}

export interface TemplateRecord {
  id: string;
  name: string;
  description: string;
  layout: string;
  aspect_ratio: string;
  split_preset: string;
  split_ratio: number;
  composition_json: Record<string, unknown>;
  subtitle_preset: string;
  is_builtin: boolean;
  created_at: string;
}

export interface AppSettings {
  whisper_model: string;
  prefer_hw_accel: boolean;
  default_export_preset: string;
  ai_llm_provider: string;
  max_upload_mb: number;
  configured_providers: Record<string, boolean>;
  detected_encoders: string[];
  worker_backend: string;
  database_dialect: string;
}

export interface DashboardStats {
  total_projects: number;
  total_highlights: number;
  total_clips: number;
  total_exports: number;
  active_tasks: number;
  storage_used_bytes: number;
  recent_projects: Project[];
  recent_exports: ExportRecord[];
  active_task_list: BackgroundTask[];
}

export interface User {
  id: string;
  email: string;
  name: string;
  email_verified?: boolean;
  auth_provider?: string;
  created_at: string;
}

export interface AuthConfig {
  google_client_id: string;
  require_google_verification: boolean;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface BillingPack {
  id: string;
  name: string;
  price_usd: number;
  amount_cents: number;
  credits: number;
  description: string;
}

export interface BillingPlansResponse {
  daily_free: {
    id: string;
    name: string;
    price_usd: number;
    daily_analysis_limit: number;
    free_exports_limit: number;
    description: string;
  };
  packs: BillingPack[];
  stripe_configured: boolean;
}

export interface CreditPurchase {
  id: string;
  pack_id: string;
  credits: number;
  amount_cents: number;
  status: string;
  created_at: string;
}

export interface BillingStatus {
  plan: string;
  daily_analysis_limit: number;
  daily_analysis_remaining: number;
  free_exports_limit: number;
  free_exports_remaining: number;
  paid_credits: number;
  total_exports_available: number;
  stripe_configured: boolean;
  purchases?: CreditPurchase[];
}
