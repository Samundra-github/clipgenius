"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  Camera,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Download,
  Film,
  Loader2,
  Pause,
  Play,
  Plus,
  Scissors,
  Sparkles,
  Square,
  Trash2,
} from "lucide-react";
import { API_BASE, api, formatBytes, formatTime, mediaUrl } from "@/lib/api";
import type { BackgroundTask, Highlight, Project } from "@/lib/types";

export default function ProjectWorkspacePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const projectId = params.id;
  const videoRef = useRef<HTMLVideoElement>(null);

  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [waveform, setWaveform] = useState<number[]>([]);
  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(15);
  const [extractedFrameUrl, setExtractedFrameUrl] = useState<string | null>(null);
  const [trimTask, setTrimTask] = useState<BackgroundTask | null>(null);
  const [trimmedResultUrl, setTrimmedResultUrl] = useState<string | null>(null);

  // Milestone 3: AI Viral Highlights state
  const [highlights, setHighlights] = useState<Highlight[]>([]);
  const [sortMode, setSortMode] = useState("score");
  const [targetDur, setTargetDur] = useState(45);
  const [maxHighlights, setMaxHighlights] = useState(6);
  const [fullTranscribe, setFullTranscribe] = useState(false);
  const [analyzeTask, setAnalyzeTask] = useState<BackgroundTask | null>(null);
  const [previewEndSec, setPreviewEndSec] = useState<number | null>(null);
  const [showManualForm, setShowManualForm] = useState(false);
  const [manualTitle, setManualTitle] = useState("");
  const [manualStart, setManualStart] = useState(0);
  const [manualEnd, setManualEnd] = useState(45);
  const [editingHlId, setEditingHlId] = useState<string | null>(null);
  const [editStart, setEditStart] = useState(0);
  const [editEnd, setEditEnd] = useState(0);
  const [creatingClipFor, setCreatingClipFor] = useState<string | null>(null);

  const loadHighlights = (sort = sortMode) => {
    api.listHighlights(projectId, sort).then(setHighlights).catch(() => {});
  };

  useEffect(() => {
    api
      .getProject(projectId)
      .then((p) => {
        setProject(p);
        setTrimEnd(Math.min(15, Math.max(1, Math.floor(p.duration_sec))));
        setManualEnd(Math.min(45, Math.max(5, Math.floor(p.duration_sec))));
        if (p.file_path) {
          api
            .getWaveform(projectId, 0, 0, 140)
            .then((wf) => setWaveform(wf.peaks))
            .catch(() => {});
        }
      })
      .catch((e) => setError(e.message));
    loadHighlights();
  }, [projectId]);

  useEffect(() => {
    loadHighlights(sortMode);
  }, [sortMode]);

  useEffect(() => {
    if (!trimTask || (trimTask.status !== "queued" && trimTask.status !== "running")) {
      return;
    }
    const timer = setInterval(async () => {
      try {
        const updated = await api.getTask(trimTask.id);
        setTrimTask(updated);
        if (updated.status === "completed" && updated.result_json?.url) {
          setTrimmedResultUrl(String(updated.result_json.url));
        }
      } catch {
        // ignore
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [trimTask]);

  useEffect(() => {
    if (!analyzeTask || (analyzeTask.status !== "queued" && analyzeTask.status !== "running")) {
      return;
    }
    const timer = setInterval(async () => {
      try {
        const updated = await api.getTask(analyzeTask.id);
        setAnalyzeTask(updated);
        if (updated.status === "completed") {
          api.getProject(projectId).then(setProject).catch(() => {});
          loadHighlights(sortMode);
        }
      } catch {
        // ignore
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [analyzeTask, projectId, sortMode]);

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    setPreviewEndSec(null);
    if (v.paused) {
      v.play();
      setPlaying(true);
    } else {
      v.pause();
      setPlaying(false);
    }
  };

  const stepFrame = (deltaFrames: number) => {
    const v = videoRef.current;
    if (!v || !project) return;
    v.pause();
    setPlaying(false);
    const step = 1 / Math.max(1, project.fps || 30);
    v.currentTime = Math.max(0, Math.min(project.duration_sec, v.currentTime + deltaFrames * step));
  };

  const handleExtractFrame = async () => {
    const t = videoRef.current?.currentTime ?? currentTime;
    const res = await api.extractFrame(projectId, t);
    setExtractedFrameUrl(mediaUrl(res.url));
  };

  const handleTrim = async () => {
    setTrimmedResultUrl(null);
    const task = await api.trimVideo(projectId, trimStart, trimEnd);
    setTrimTask(task);
  };

  const handleAnalyze = async () => {
    const task = await api.analyzeProject(projectId, {
      target_duration: targetDur,
      max_highlights: maxHighlights,
      full_transcribe: fullTranscribe,
    });
    setAnalyzeTask(task);
  };

  const previewHighlight = (hl: Highlight) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = hl.start_sec;
    setPreviewEndSec(hl.end_sec);
    v.play();
    setPlaying(true);
  };

  const handleCreateManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualTitle.trim()) return;
    await api.createHighlight(projectId, {
      start_sec: manualStart,
      end_sec: manualEnd,
      title: manualTitle.trim(),
    });
    setManualTitle("");
    setShowManualForm(false);
    loadHighlights();
  };

  const handleOpenEditor = async (hl: Highlight) => {
    setCreatingClipFor(hl.id);
    try {
      const clip = await api.createClip(projectId, {
        highlight_id: hl.id,
        name: hl.title,
        start_sec: hl.start_sec,
        end_sec: hl.end_sec,
      });
      router.push(`/projects/${projectId}/editor/${clip.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create clip");
      setCreatingClipFor(null);
    }
  };

  if (error) {
    return <div className="p-8 text-red-300 text-sm">Error: {error}</div>;
  }
  if (!project) {
    return <div className="p-8 text-zinc-400 text-sm">Loading project...</div>;
  }

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link
            href="/projects"
            className="p-2 rounded-lg bg-panel border border-borderSubtle hover:bg-panelHover text-zinc-300"
          >
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div>
            <h1 className="text-xl font-bold text-white">{project.name}</h1>
            <p className="text-xs text-zinc-400">
              {project.original_filename} • {project.width}×{project.height} •{" "}
              {project.fps} fps • {formatTime(project.duration_sec)} •{" "}
              {formatBytes(project.file_size_bytes)}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {project.analysis_provider && (
            <span className="text-[11px] px-2.5 py-1 rounded-full bg-zinc-900 border border-zinc-800 text-zinc-300">
              AI: {project.analysis_provider}
            </span>
          )}
          <span className="text-xs px-3 py-1 rounded-full bg-violet-600/20 text-violet-300 border border-violet-500/30">
            {project.status}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-panel border border-borderSubtle rounded-2xl overflow-hidden flex flex-col">
          {project.file_path ? (
            <>
              <video
                ref={videoRef}
                controls
                preload="metadata"
                onTimeUpdate={(e) => {
                  const t = e.currentTarget.currentTime;
                  setCurrentTime(t);
                  if (previewEndSec !== null && t >= previewEndSec) {
                    e.currentTarget.pause();
                    setPreviewEndSec(null);
                    setPlaying(false);
                  }
                }}
                onPlay={() => setPlaying(true)}
                onPause={() => setPlaying(false)}
                className="w-full max-h-[420px] bg-black"
                src={`${API_BASE}/api/media/video/${project.id}`}
              />
              <div className="p-4 border-t border-borderSubtle space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <button
                      onClick={togglePlay}
                      className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-medium text-white inline-flex items-center gap-1.5"
                    >
                      {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                      {playing ? "Pause" : "Play"}
                    </button>
                    <button
                      onClick={() => stepFrame(-1)}
                      className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 hover:bg-zinc-800 text-xs text-zinc-200 inline-flex items-center gap-1"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" /> -1f
                    </button>
                    <button
                      onClick={() => stepFrame(1)}
                      className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 hover:bg-zinc-800 text-xs text-zinc-200 inline-flex items-center gap-1"
                    >
                      +1f <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                    <span className="text-xs font-mono text-zinc-300 ml-2">
                      {currentTime.toFixed(2)}s / {project.duration_sec.toFixed(2)}s
                    </span>
                  </div>
                  <button
                    onClick={handleExtractFrame}
                    className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-zinc-700 hover:border-violet-500 text-xs text-zinc-200 inline-flex items-center gap-1.5"
                  >
                    <Camera className="w-3.5 h-3.5 text-violet-400" /> Extract Frame
                  </button>
                </div>

                {waveform.length > 0 && (
                  <div
                    className="h-14 bg-zinc-950 rounded-xl border border-zinc-800 px-2 flex items-center gap-[2px] cursor-pointer"
                    onClick={(e) => {
                      const rect = e.currentTarget.getBoundingClientRect();
                      const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                      if (videoRef.current) {
                        videoRef.current.currentTime = ratio * project.duration_sec;
                      }
                    }}
                    title="Click waveform to seek"
                  >
                    {waveform.map((pk, idx) => {
                      const posRatio = idx / waveform.length;
                      const playRatio = project.duration_sec ? currentTime / project.duration_sec : 0;
                      const passed = posRatio <= playRatio;
                      return (
                        <div
                          key={idx}
                          className={`flex-1 rounded-full ${passed ? "bg-violet-500" : "bg-zinc-700"}`}
                          style={{ height: `${Math.max(10, Math.round(pk * 100))}%` }}
                        />
                      );
                    })}
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="h-64 flex items-center justify-center text-zinc-500 text-sm">
              <Film className="w-6 h-6 mr-2" /> Media not uploaded yet
            </div>
          )}
        </div>

        <div className="space-y-4">
          {/* AI Viral Moment Analysis Card */}
          <div className="bg-panel border border-violet-500/30 rounded-2xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-violet-400" /> AI Viral Moment Detection
            </h2>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div>
                <label className="text-zinc-400 block mb-1">Clip Target (s)</label>
                <input
                  type="number"
                  min={15}
                  max={120}
                  value={targetDur}
                  onChange={(e) => setTargetDur(Number(e.target.value))}
                  className="w-full px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-white"
                />
              </div>
              <div>
                <label className="text-zinc-400 block mb-1">Max Highlights</label>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={maxHighlights}
                  onChange={(e) => setMaxHighlights(Number(e.target.value))}
                  className="w-full px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-white"
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-[11px] text-zinc-400">
              <input
                type="checkbox"
                checked={fullTranscribe}
                onChange={(e) => setFullTranscribe(e.target.checked)}
                className="accent-violet-500"
              />
              Force full-stream Whisper (slower on 1h+ VODs; off = Fast Smart Scan)
            </label>
            <div className="flex gap-2">
              <button
                onClick={handleAnalyze}
                disabled={!project.file_path || analyzeTask?.status === "running"}
                className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 disabled:opacity-40 text-xs font-semibold text-white flex items-center justify-center gap-2"
              >
                {analyzeTask?.status === "running" ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Sparkles className="w-4 h-4" />
                )}
                {analyzeTask?.status === "running"
                  ? "Analyzing..."
                  : "Analyze Full Video with AI"}
              </button>
              {analyzeTask && (analyzeTask.status === "running" || analyzeTask.status === "queued") && (
                <button
                  onClick={async () => {
                    await api.cancelTask(analyzeTask.id);
                    const u = await api.getTask(analyzeTask.id);
                    setAnalyzeTask(u);
                  }}
                  className="px-3 py-2.5 rounded-xl bg-red-950/60 border border-red-500/40 text-xs text-red-200 hover:bg-red-900/60"
                >
                  Cancel
                </button>
              )}
            </div>
            {analyzeTask && (
              <div className="text-xs space-y-1.5 pt-1">
                <div className="flex justify-between text-zinc-300">
                  <span>{analyzeTask.stage}</span>
                  <span className="text-violet-400 font-semibold">{analyzeTask.progress}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-violet-600 to-blue-500 transition-all"
                    style={{ width: `${analyzeTask.progress}%` }}
                  />
                </div>
                {analyzeTask.message && (
                  <div className="text-[11px] text-zinc-400">{analyzeTask.message}</div>
                )}
                {analyzeTask.error_message && (
                  <div className="text-[11px] text-red-400">{analyzeTask.error_message}</div>
                )}
              </div>
            )}
          </div>

          <div className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-3 text-xs">
            <h2 className="text-sm font-semibold text-white">Source Metadata</h2>
            <MetaRow label="Resolution" value={`${project.width} × ${project.height}`} />
            <MetaRow label="Frame Rate" value={`${project.fps} FPS`} />
            <MetaRow label="Duration" value={formatTime(project.duration_sec)} />
            <MetaRow label="File Size" value={formatBytes(project.file_size_bytes)} />
            <MetaRow label="Video Codec" value={project.video_codec || "—"} />
            <MetaRow
              label="Audio"
              value={
                project.audio_codec
                  ? `${project.audio_codec} • ${project.audio_sample_rate} Hz`
                  : "None"
              }
            />
          </div>

          <div className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Scissors className="w-4 h-4 text-blue-400" /> Quick Trim Tool
            </h2>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div>
                <label className="text-zinc-400 block mb-1">Start (sec)</label>
                <input
                  type="number"
                  step="0.5"
                  min={0}
                  max={project.duration_sec}
                  value={trimStart}
                  onChange={(e) => setTrimStart(Number(e.target.value))}
                  className="w-full px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-white"
                />
              </div>
              <div>
                <label className="text-zinc-400 block mb-1">End (sec)</label>
                <input
                  type="number"
                  step="0.5"
                  min={0.5}
                  max={project.duration_sec}
                  value={trimEnd}
                  onChange={(e) => setTrimEnd(Number(e.target.value))}
                  className="w-full px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-white"
                />
              </div>
            </div>
            <button
              onClick={handleTrim}
              disabled={!project.file_path || trimTask?.status === "running"}
              className="w-full py-2 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-xs font-semibold text-white flex items-center justify-center gap-1.5"
            >
              {trimTask?.status === "running" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
              Trim Segment ({Math.max(0, trimEnd - trimStart).toFixed(1)}s)
            </button>
            {trimTask && (
              <div className="text-xs text-zinc-300 space-y-1">
                <div className="flex justify-between">
                  <span>{trimTask.stage}</span>
                  <span className="text-violet-400">{trimTask.progress}%</span>
                </div>
                {trimmedResultUrl && (
                  <a
                    href={mediaUrl(trimmedResultUrl)}
                    download
                    className="inline-flex items-center gap-1.5 text-emerald-400 hover:underline pt-1"
                  >
                    <Download className="w-3.5 h-3.5" /> Download Trimmed MP4
                  </a>
                )}
              </div>
            )}
          </div>

          {extractedFrameUrl && (
            <div className="bg-panel border border-borderSubtle rounded-2xl p-4 space-y-2">
              <div className="text-xs font-semibold text-white">Extracted Frame</div>
              <img
                src={extractedFrameUrl}
                alt="Extracted frame"
                className="w-full rounded-lg border border-zinc-800"
              />
            </div>
          )}
        </div>
      </div>

      {/* Milestone 3: AI Results Dashboard */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-white">
              AI Viral Highlights ({highlights.length})
            </h2>
            <p className="text-xs text-zinc-400">
              Estimated engagement scores based on speech, audio spikes, visual motion, and context.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={sortMode}
              onChange={(e) => setSortMode(e.target.value)}
              className="px-3 py-2 rounded-xl bg-panel border border-borderSubtle text-xs text-white"
            >
              <option value="score">Sort: Highest AI Score</option>
              <option value="earliest">Sort: Earliest Timestamp</option>
              <option value="latest">Sort: Latest Timestamp</option>
              <option value="shortest">Sort: Shortest Duration</option>
              <option value="longest">Sort: Longest Duration</option>
            </select>
            <button
              onClick={() => setShowManualForm(!showManualForm)}
              className="px-3.5 py-2 rounded-xl bg-panel border border-borderSubtle hover:border-violet-500 text-xs font-medium text-white inline-flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5 text-violet-400" /> Add Manual Clip
            </button>
          </div>
        </div>

        {showManualForm && (
          <form
            onSubmit={handleCreateManual}
            className="bg-panel border border-borderSubtle rounded-2xl p-4 grid grid-cols-1 md:grid-cols-5 gap-3 items-end"
          >
            <div className="md:col-span-2">
              <label className="text-xs text-zinc-400 block mb-1">Highlight Title</label>
              <input
                value={manualTitle}
                onChange={(e) => setManualTitle(e.target.value)}
                placeholder="e.g., 1v4 Clutch Moment"
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-xs text-white"
              />
            </div>
            <div>
              <label className="text-xs text-zinc-400 block mb-1">Start (sec)</label>
              <input
                type="number"
                step="0.5"
                min={0}
                value={manualStart}
                onChange={(e) => setManualStart(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-xs text-white"
              />
            </div>
            <div>
              <label className="text-xs text-zinc-400 block mb-1">End (sec)</label>
              <input
                type="number"
                step="0.5"
                min={1}
                value={manualEnd}
                onChange={(e) => setManualEnd(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-xs text-white"
              />
            </div>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-semibold text-white"
            >
              Create Highlight
            </button>
          </form>
        )}

        {highlights.length === 0 ? (
          <div className="bg-panel border border-dashed border-zinc-800 rounded-2xl p-10 text-center text-xs text-zinc-400">
            Click &ldquo;Analyze Full Video with AI&rdquo; above to transcribe speech and discover viral highlights, or add a manual clip range.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {highlights.map((hl) => (
              <div
                key={hl.id}
                className={`bg-panel border rounded-2xl p-4 flex gap-4 transition ${
                  hl.selected ? "border-violet-500" : "border-borderSubtle"
                }`}
              >
                <div className="w-32 shrink-0 space-y-2">
                  {hl.thumbnail_url ? (
                    <img
                      src={mediaUrl(hl.thumbnail_url)}
                      alt={hl.title}
                      className="w-32 h-20 object-cover rounded-xl border border-zinc-800"
                    />
                  ) : (
                    <div className="w-32 h-20 rounded-xl bg-zinc-900 flex items-center justify-center text-zinc-600 text-xs">
                      No preview
                    </div>
                  )}
                  <div className="text-center py-1 rounded-lg bg-gradient-to-r from-violet-600/20 to-blue-600/20 border border-violet-500/30">
                    <div className="text-[10px] text-zinc-400">AI Score</div>
                    <div className="text-base font-bold text-violet-300">
                      {Math.round(hl.ai_score)}/100
                    </div>
                  </div>
                </div>

                <div className="flex-1 min-w-0 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-semibold text-sm text-white truncate">
                      {hl.title}
                    </h3>
                    <button
                      onClick={async () => {
                        await api.updateHighlight(hl.id, { selected: !hl.selected });
                        loadHighlights();
                      }}
                      className="text-zinc-400 hover:text-violet-400"
                      title="Select highlight"
                    >
                      {hl.selected ? (
                        <CheckSquare className="w-4 h-4 text-violet-400" />
                      ) : (
                        <Square className="w-4 h-4" />
                      )}
                    </button>
                  </div>

                  {editingHlId === hl.id ? (
                    <div className="flex items-center gap-2 text-xs">
                      <input
                        type="number"
                        step="0.5"
                        value={editStart}
                        onChange={(e) => setEditStart(Number(e.target.value))}
                        className="w-20 px-2 py-1 rounded bg-zinc-900 border border-zinc-700 text-white"
                      />
                      <span>→</span>
                      <input
                        type="number"
                        step="0.5"
                        value={editEnd}
                        onChange={(e) => setEditEnd(Number(e.target.value))}
                        className="w-20 px-2 py-1 rounded bg-zinc-900 border border-zinc-700 text-white"
                      />
                      <button
                        onClick={async () => {
                          await api.updateHighlight(hl.id, { start_sec: editStart, end_sec: editEnd });
                          setEditingHlId(null);
                          loadHighlights();
                        }}
                        className="px-2 py-1 rounded bg-violet-600 text-white"
                      >
                        Save
                      </button>
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
                      <span className="font-mono text-zinc-200">
                        {formatTime(hl.start_sec)} – {formatTime(hl.end_sec)}
                      </span>
                      <span>({hl.duration_sec.toFixed(1)}s)</span>
                      <button
                        onClick={() => {
                          setEditingHlId(hl.id);
                          setEditStart(hl.start_sec);
                          setEditEnd(hl.end_sec);
                        }}
                        className="text-blue-400 hover:underline"
                      >
                        Adjust Times
                      </button>
                    </div>
                  )}

                  <p className="text-xs text-zinc-300 line-clamp-2">{hl.description}</p>
                  <p className="text-[11px] text-zinc-400 italic line-clamp-2">
                    &ldquo;{hl.transcript_preview}&rdquo;
                  </p>
                  <p className="text-[11px] text-emerald-400/90">{hl.reason}</p>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      onClick={() => previewHighlight(hl)}
                      className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-zinc-700 hover:border-zinc-500 text-xs text-white inline-flex items-center gap-1"
                    >
                      <Play className="w-3 h-3" /> Preview
                    </button>
                    <button
                      onClick={() => handleOpenEditor(hl)}
                      disabled={creatingClipFor === hl.id}
                      className="px-3 py-1.5 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 text-xs font-medium text-white inline-flex items-center gap-1"
                    >
                      {creatingClipFor === hl.id ? (
                        <Loader2 className="w-3 h-3 animate-spin" />
                      ) : (
                        <Scissors className="w-3 h-3" />
                      )}
                      Edit Clip & Layout
                    </button>
                    <button
                      onClick={async () => {
                        await api.deleteHighlight(hl.id);
                        loadHighlights();
                      }}
                      className="p-1.5 rounded-lg text-zinc-500 hover:text-red-400 ml-auto"
                      title="Delete highlight"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function MetaRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between py-1.5 border-b border-zinc-800/70">
      <span className="text-zinc-400">{label}</span>
      <span className="text-zinc-100 font-medium">{value}</span>
    </div>
  );
}
