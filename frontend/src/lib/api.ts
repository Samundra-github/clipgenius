import type {
  AppSettings,
  AuthConfig,
  AuthResponse,
  BackgroundTask,
  BillingPlansResponse,
  BillingStatus,
  ClipProject,
  DashboardStats,
  ExportRecord,
  Highlight,
  Project,
  TemplateRecord,
  User,
} from "./types";

export const API_STORAGE_KEY = "clipgenius_api_url";
export const AUTH_TOKEN_KEY = "clipgenius_auth_token";

export function getAuthToken(): string {
  if (typeof window === "undefined") return "";
  return (window.localStorage.getItem(AUTH_TOKEN_KEY) || "").trim();
}

export function setAuthToken(token: string | null): void {
  if (typeof window === "undefined") return;
  const cleaned = (token || "").trim();
  if (cleaned) {
    window.localStorage.setItem(AUTH_TOKEN_KEY, cleaned);
  } else {
    window.localStorage.removeItem(AUTH_TOKEN_KEY);
  }
  window.dispatchEvent(new Event("clipgenius-auth-change"));
}

function authHeaders(): Record<string, string> {
  const token = getAuthToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function normalizeClientApiBase(raw: string): string {
  const cleaned = raw.trim().replace(/\/+$/, "");
  if (!cleaned) return "";
  if (
    typeof window !== "undefined" &&
    window.location.protocol === "https:" &&
    cleaned.startsWith("http://") &&
    !cleaned.startsWith("http://localhost") &&
    !cleaned.startsWith("http://127.0.0.1")
  ) {
    return "https://" + cleaned.slice("http://".length);
  }
  return cleaned;
}

export function getApiBaseOverride(): string {
  if (typeof window === "undefined") return "";
  return (window.localStorage.getItem(API_STORAGE_KEY) || "")
    .trim()
    .replace(/\/+$/, "");
}

export function setApiBaseOverride(url: string): void {
  if (typeof window === "undefined") return;
  const cleaned = url.trim().replace(/\/+$/, "");
  if (cleaned) {
    window.localStorage.setItem(API_STORAGE_KEY, cleaned);
  } else {
    window.localStorage.removeItem(API_STORAGE_KEY);
  }
}

export function getApiBase(): string {
  const override = getApiBaseOverride();
  if (override) return normalizeClientApiBase(override);
  const envUrl = (process.env.NEXT_PUBLIC_API_URL || "").trim().replace(/\/+$/, "");
  if (envUrl) return normalizeClientApiBase(envUrl);
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    if (host === "localhost" || host === "127.0.0.1") {
      return "http://127.0.0.1:8010";
    }
    return "";
  }
  return (process.env.INTERNAL_API_URL || "http://127.0.0.1:8010").replace(
    /\/+$/,
    ""
  );
}

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8010";

export function mediaUrl(pathOrRelative?: string | null): string {
  if (!pathOrRelative) return "";
  if (pathOrRelative.startsWith("http")) return pathOrRelative;
  return `${getApiBase()}${pathOrRelative}`;
}

export function formatBytes(bytes: number): string {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let val = bytes;
  while (val >= 1024 && i < units.length - 1) {
    val /= 1024;
    i++;
  }
  return `${val.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}

export function formatTime(seconds: number): string {
  const s = Math.max(0, seconds);
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const secs = Math.floor(s % 60);
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${getApiBase()}${path}`;
  const requestInit: RequestInit = {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...authHeaders(),
      ...(init?.headers || {}),
    },
  };
  let res: Response;
  try {
    res = await fetch(url, requestInit);
  } catch (err) {
    if (err instanceof TypeError) {
      await new Promise((r) => setTimeout(r, 2500));
      res = await fetch(url, requestInit);
    } else {
      throw err;
    }
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || data.message || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  health: () => req<Record<string, unknown>>("/api/health"),
  dashboard: () => req<DashboardStats>("/api/dashboard/stats"),
  listProjects: () => req<Project[]>("/api/projects"),
  getProject: (id: string) => req<Project>(`/api/projects/${id}`),
  createProject: (name: string) =>
    req<Project>("/api/projects", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  renameProject: (id: string, name: string) =>
    req<Project>(`/api/projects/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),
  deleteProject: (id: string) =>
    req<{ deleted: boolean }>(`/api/projects/${id}`, { method: "DELETE" }),

  importUrl: (url: string, name?: string, quality = "720p") =>
    req<{ project: Project; task: BackgroundTask }>("/api/projects/import-url", {
      method: "POST",
      body: JSON.stringify({ url, name, quality }),
    }),

  async uploadFileChunked(
    file: File,
    projectName: string,
    onProgress: (pct: number, speedMBs: number, uploadedBytes: number) => void
  ): Promise<Project> {
    const chunkSize = 8 * 1024 * 1024; // 8 MB chunks for reliable remote/tunnel uploads
    const totalChunks = Math.max(1, Math.ceil(file.size / chunkSize));
    const initRes = await req<{ upload_id: string; project_id: string }>(
      "/api/uploads/init",
      {
        method: "POST",
        body: JSON.stringify({
          filename: file.name,
          total_size: file.size,
          total_chunks: totalChunks,
          project_name: projectName || file.name.replace(/\.[^/.]+$/, ""),
        }),
      }
    );

    const startTime = performance.now();
    let uploadedBytes = 0;
    let nextIndex = 0;
    const concurrency = Math.min(2, totalChunks);

    const uploadOne = async (idx: number) => {
      const start = idx * chunkSize;
      const end = Math.min(file.size, start + chunkSize);
      const blob = file.slice(start, end);

      for (let attempt = 0; attempt < 3; attempt++) {
        const fd = new FormData();
        fd.append("file", blob, `chunk_${idx}.part`);
        const chunkRes = await fetch(
          `${getApiBase()}/api/uploads/${initRes.upload_id}/chunk?index=${idx}`,
          { method: "PUT", body: fd, headers: authHeaders() }
        );
        if (chunkRes.ok) {
          uploadedBytes += end - start;
          const elapsedSec = Math.max(0.1, (performance.now() - startTime) / 1000);
          const speedMBs = uploadedBytes / (1024 * 1024) / elapsedSec;
          onProgress(
            Math.round((uploadedBytes / file.size) * 95),
            speedMBs,
            uploadedBytes
          );
          return;
        }
        if (attempt === 2) {
          const err = await chunkRes.json().catch(() => ({}));
          throw new Error(err.detail || `Chunk ${idx} upload failed`);
        }
        await new Promise((r) => setTimeout(r, 400 * (attempt + 1)));
      }
    };

    const workers = Array.from({ length: concurrency }, async () => {
      while (nextIndex < totalChunks) {
        const idx = nextIndex++;
        await uploadOne(idx);
      }
    });
    await Promise.all(workers);

    const completed = await req<Project>(
      `/api/uploads/${initRes.upload_id}/complete`,
      { method: "POST" }
    );
    onProgress(100, 0, file.size);
    return completed;
  },

  listTasks: (projectId?: string) =>
    req<BackgroundTask[]>(
      projectId ? `/api/tasks?project_id=${projectId}` : "/api/tasks"
    ),
  getTask: (id: string) => req<BackgroundTask>(`/api/tasks/${id}`),
  retryTask: (id: string) =>
    req<BackgroundTask>(`/api/tasks/${id}/retry`, { method: "POST" }),
  cancelTask: (id: string) =>
    req<{ cancelled: boolean }>(`/api/tasks/${id}/cancel`, { method: "POST" }),

  listTemplates: () => req<TemplateRecord[]>("/api/templates"),
  createTemplate: (body: Partial<TemplateRecord>) =>
    req<TemplateRecord>("/api/templates", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteTemplate: (id: string) =>
    req<{ deleted: boolean }>(`/api/templates/${id}`, { method: "DELETE" }),

  getSettings: () => req<AppSettings>("/api/settings"),
  updateSettings: (body: Partial<AppSettings>) =>
    req<AppSettings>("/api/settings", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  // Milestone 2: Video Engine
  extractFrame: (projectId: string, timestampSec: number) =>
    req<{ timestamp_sec: number; url: string; width: number; height: number }>(
      `/api/projects/${projectId}/frame`,
      { method: "POST", body: JSON.stringify({ timestamp_sec: timestampSec }) }
    ),
  getFilmstrip: (projectId: string, start = 0, end = 0, count = 12) =>
    req<{ items: { timestamp_sec: number; url: string }[] }>(
      `/api/projects/${projectId}/filmstrip?start=${start}&end=${end}&count=${count}`
    ),
  getWaveform: (projectId: string, start = 0, end = 0, bins = 200) =>
    req<{ start_sec: number; end_sec: number; duration_sec: number; peaks: number[] }>(
      `/api/projects/${projectId}/waveform?start=${start}&end=${end}&bins=${bins}`
    ),
  trimVideo: (projectId: string, startSec: number, endSec: number) =>
    req<BackgroundTask>(`/api/projects/${projectId}/trim`, {
      method: "POST",
      body: JSON.stringify({ start_sec: startSec, end_sec: endSec }),
    }),

  // Milestone 3+: AI Analysis, Clips, Exports
  analyzeProject: (
    projectId: string,
    opts?: {
      target_duration?: number;
      max_highlights?: number;
      whisper_model?: string;
      full_transcribe?: boolean;
    }
  ) =>
    req<BackgroundTask>(`/api/projects/${projectId}/analyze`, {
      method: "POST",
      body: JSON.stringify(opts || {}),
    }),
  listHighlights: (projectId: string, sort = "score") =>
    req<Highlight[]>(`/api/projects/${projectId}/highlights?sort=${sort}`),
  createHighlight: (
    projectId: string,
    body: { start_sec: number; end_sec: number; title: string; description?: string; reason?: string }
  ) =>
    req<Highlight>(`/api/projects/${projectId}/highlights`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateHighlight: (
    highlightId: string,
    body: { start_sec?: number; end_sec?: number; title?: string; description?: string; selected?: boolean }
  ) =>
    req<Highlight>(`/api/highlights/${highlightId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteHighlight: (highlightId: string) =>
    req<{ deleted: boolean }>(`/api/highlights/${highlightId}`, { method: "DELETE" }),
  listProjectClips: (projectId: string) =>
    req<ClipProject[]>(`/api/projects/${projectId}/clips`),
  createClip: (
    projectId: string,
    body: {
      highlight_id?: string;
      name?: string;
      start_sec?: number;
      end_sec?: number;
      layout?: string;
      aspect_ratio?: string;
      output_width?: number;
      output_height?: number;
      split_preset?: string;
      split_ratio?: number;
    }
  ) =>
    req<ClipProject>(`/api/projects/${projectId}/clips`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getClip: (clipId: string) => req<ClipProject>(`/api/clips/${clipId}`),
  updateClip: (clipId: string, body: Record<string, unknown>) =>
    req<ClipProject>(`/api/clips/${clipId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  detectRegions: (clipId: string, timestampSec?: number, apply = false) =>
    req<{
      frame_url: string;
      timestamp_sec: number;
      source_width: number;
      source_height: number;
      facecam_crop: Record<string, number>;
      gameplay_crop: Record<string, number>;
      face_detected: boolean;
      confidence: number;
    }>(`/api/clips/${clipId}/detect-regions`, {
      method: "POST",
      body: JSON.stringify({ timestamp_sec: timestampSec, apply }),
    }),
  previewClipFrame: (clipId: string, body: Record<string, unknown>) =>
    req<{ preview_url: string; width: number; height: number }>(
      `/api/clips/${clipId}/preview-frame`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  trackClip: (clipId: string) =>
    req<BackgroundTask>(`/api/clips/${clipId}/track`, { method: "POST" }),
  addKeyframe: (
    clipId: string,
    body: {
      time_sec: number;
      target: "facecam" | "gameplay";
      crop: Record<string, number>;
      interpolation: "linear" | "hold";
    }
  ) =>
    req<ClipProject>(`/api/clips/${clipId}/keyframes`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteKeyframe: (clipId: string, kfId: string) =>
    req<ClipProject>(`/api/clips/${clipId}/keyframes/${kfId}`, {
      method: "DELETE",
    }),
  acceptTrackingSuggestions: (clipId: string) =>
    req<ClipProject>(`/api/clips/${clipId}/keyframes/accept-suggestions`, {
      method: "POST",
    }),
  generateSubtitles: (clipId: string, maxWords = 4, preset?: string) =>
    req<ClipProject>(
      `/api/clips/${clipId}/subtitles/generate?max_words=${maxWords}${
        preset ? `&preset=${preset}` : ""
      }`,
      { method: "POST" }
    ),
  updateSubtitles: (clipId: string, subtitles_json: Record<string, unknown>) =>
    req<ClipProject>(`/api/clips/${clipId}/subtitles`, {
      method: "PATCH",
      body: JSON.stringify({ subtitles_json }),
    }),
  async uploadBackgroundMusic(clipId: string, file: File): Promise<ClipProject> {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${getApiBase()}/api/clips/${clipId}/music`, {
      method: "POST",
      body: fd,
      headers: authHeaders(),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Music upload failed");
    }
    return res.json();
  },
  deleteBackgroundMusic: (clipId: string) =>
    req<ClipProject>(`/api/clips/${clipId}/music`, { method: "DELETE" }),
  exportClip: (
    clipId: string,
    body: {
      preset: string;
      width?: number;
      height?: number;
      fps?: number;
      bitrate?: string;
      codec?: string;
      use_hw_accel?: boolean;
    }
  ) =>
    req<{ export: ExportRecord; task: BackgroundTask }>(
      `/api/clips/${clipId}/export`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  listExports: (projectId?: string, clipId?: string) => {
    const qs = new URLSearchParams();
    if (projectId) qs.set("project_id", projectId);
    if (clipId) qs.set("clip_id", clipId);
    const q = qs.toString();
    return req<ExportRecord[]>(q ? `/api/exports?${q}` : "/api/exports");
  },
  getAuthConfig: () => req<AuthConfig>("/api/auth/config"),
  googleLogin: (id_token: string) =>
    req<AuthResponse>("/api/auth/google", {
      method: "POST",
      body: JSON.stringify({ id_token }),
    }),
  register: (name: string, email: string, password: string) =>
    req<AuthResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ name, email, password }),
    }),
  login: (email: string, password: string) =>
    req<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => req<User>("/api/auth/me"),
  logout: () =>
    req<{ ok: boolean }>("/api/auth/logout", { method: "POST" }).catch(() => ({
      ok: true,
    })),
  getBillingPlans: () => req<BillingPlansResponse>("/api/billing/plans"),
  getBillingStatus: () => req<BillingStatus>("/api/billing/status"),
  createCheckout: (pack_id: string) =>
    req<{ checkout_url: string; session_id: string }>(
      "/api/billing/checkout",
      { method: "POST", body: JSON.stringify({ pack_id }) }
    ),
  verifyCheckoutSession: (session_id: string) =>
    req<BillingStatus>("/api/billing/verify-session", {
      method: "POST",
      body: JSON.stringify({ session_id }),
    }),
};
