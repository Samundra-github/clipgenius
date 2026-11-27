"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  Captions,
  Check,
  Crop,
  Download,
  Film,
  Loader2,
  Music,
  Redo2,
  Rocket,
  Sliders,
  Sparkles,
  Trash2,
  Undo2,
  Volume2,
  VolumeX,
} from "lucide-react";
import CropEditor from "@/components/CropEditor";
import LayoutSelector from "@/components/LayoutSelector";
import TimelineEditor from "@/components/TimelineEditor";
import { API_BASE, api, formatBytes, mediaUrl } from "@/lib/api";
import {
  computeLayoutPanels,
  drawPanelToCanvas,
  resolveOutputDimensions,
} from "@/lib/layoutMath";
import type {
  BackgroundTask,
  ClipProject,
  CropBox,
  ExportRecord,
  Keyframe,
  Project,
  SubtitlesConfig,
} from "@/lib/types";

type EditorTab = "crop" | "timeline" | "subtitles" | "audio" | "export";

const SUB_PRESETS = [
  { id: "gaming", label: "Gaming Captions" },
  { id: "bold_viral", label: "Bold Viral" },
  { id: "minimal", label: "Minimal" },
  { id: "podcast", label: "Podcast" },
  { id: "word_by_word", label: "Word-by-Word" },
  { id: "custom", label: "Custom" },
];

const SUB_PRESET_STYLES: Record<string, Partial<SubtitlesConfig>> = {
  gaming: {
    font_family: "Arial",
    font_size: 60,
    primary_color: "#FFFFFF",
    highlight_color: "#FACC15",
    outline_width: 5,
    bg_enabled: false,
    position_y: 0.72,
    animation: "pop",
    word_highlight: true,
  },
  bold_viral: {
    font_family: "Impact",
    font_size: 72,
    primary_color: "#FFFFFF",
    highlight_color: "#22C55E",
    outline_width: 6,
    bg_enabled: false,
    position_y: 0.54,
    animation: "pop",
    word_highlight: true,
  },
  minimal: {
    font_family: "Arial",
    font_size: 46,
    primary_color: "#F4F4F5",
    highlight_color: "#A78BFA",
    outline_width: 2,
    bg_enabled: false,
    position_y: 0.78,
    animation: "none",
    word_highlight: false,
  },
  podcast: {
    font_family: "Arial",
    font_size: 52,
    primary_color: "#FFFFFF",
    highlight_color: "#60A5FA",
    outline_width: 2,
    bg_enabled: true,
    position_y: 0.75,
    animation: "none",
    word_highlight: true,
  },
  word_by_word: {
    font_family: "Arial",
    font_size: 68,
    primary_color: "#FFFFFF",
    highlight_color: "#F43F5E",
    outline_width: 5,
    bg_enabled: false,
    position_y: 0.58,
    animation: "pop",
    word_highlight: true,
  },
};

function interpolateCropClient(
  base: CropBox,
  keyframes: Keyframe[],
  target: "facecam" | "gameplay",
  relSec: number
): CropBox {
  const kfs = keyframes
    .filter((k) => k.target === target)
    .sort((a, b) => a.time_sec - b.time_sec);
  if (kfs.length === 0) return base;
  if (relSec <= kfs[0].time_sec) return kfs[0].crop;
  if (relSec >= kfs[kfs.length - 1].time_sec) return kfs[kfs.length - 1].crop;
  for (let i = 0; i < kfs.length - 1; i++) {
    const a = kfs[i];
    const b = kfs[i + 1];
    if (relSec >= a.time_sec && relSec <= b.time_sec) {
      if (a.interpolation === "hold" || b.time_sec <= a.time_sec) return a.crop;
      const alpha = (relSec - a.time_sec) / (b.time_sec - a.time_sec);
      return {
        x: a.crop.x + (b.crop.x - a.crop.x) * alpha,
        y: a.crop.y + (b.crop.y - a.crop.y) * alpha,
        w: a.crop.w + (b.crop.w - a.crop.w) * alpha,
        h: a.crop.h + (b.crop.h - a.crop.h) * alpha,
        zoom: a.crop.zoom + (b.crop.zoom - a.crop.zoom) * alpha,
        pan_x: a.crop.pan_x + (b.crop.pan_x - a.crop.pan_x) * alpha,
        pan_y: a.crop.pan_y + (b.crop.pan_y - a.crop.pan_y) * alpha,
      };
    }
  }
  return base;
}

export default function VideoEditorPage() {
  const params = useParams<{ id: string; clipId: string }>();
  const router = useRouter();
  const { id: projectId, clipId } = params;

  const hiddenVideoRef = useRef<HTMLVideoElement>(null);
  const liveCanvasRef = useRef<HTMLCanvasElement>(null);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [project, setProject] = useState<Project | null>(null);
  const [clip, setClip] = useState<ClipProject | null>(null);
  const [tab, setTab] = useState<EditorTab>("crop");
  const [saveState, setSaveState] = useState<"saved" | "saving" | "error">("saved");
  const [history, setHistory] = useState<ClipProject[]>([]);
  const [redoStack, setRedoStack] = useState<ClipProject[]>([]);

  const [playing, setPlaying] = useState(false);
  const [playheadRel, setPlayheadRel] = useState(0);

  const [trackTask, setTrackTask] = useState<BackgroundTask | null>(null);
  const [exportTask, setExportTask] = useState<BackgroundTask | null>(null);
  const [exportsList, setExportsList] = useState<ExportRecord[]>([]);
  const [exportPreset, setExportPreset] = useState("standard");
  const [exportCodec, setExportCodec] = useState("h264");
  const [customW, setCustomW] = useState(1080);
  const [customH, setCustomH] = useState(1920);
  const [customFps, setCustomFps] = useState(30);
  const [customBitrate, setCustomBitrate] = useState("8M");
  const [useHwAccel, setUseHwAccel] = useState(true);
  const [subBusy, setSubBusy] = useState(false);

  const loadExports = useCallback(() => {
    api.listExports(projectId, clipId).then(setExportsList).catch(() => {});
  }, [projectId, clipId]);

  useEffect(() => {
    api.getProject(projectId).then(setProject).catch(console.error);
    api.getClip(clipId).then((c) => {
      setClip(c);
      setCustomW(c.output_width);
      setCustomH(c.output_height);
    }).catch(console.error);
    loadExports();
  }, [projectId, clipId, loadExports]);

  // Debounced autosave
  const applyPatch = useCallback(
    (patch: Partial<ClipProject>, recordHistory = true) => {
      setClip((prev) => {
        if (!prev) return prev;
        if (recordHistory) {
          setHistory((h) => [...h.slice(-24), prev]);
          setRedoStack([]);
        }
        const next = { ...prev, ...patch };
        setSaveState("saving");
        if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
        saveTimerRef.current = setTimeout(() => {
          api
            .updateClip(clipId, patch as Record<string, unknown>)
            .then(() => setSaveState("saved"))
            .catch(() => setSaveState("error"));
        }, 450);
        return next;
      });
    },
    [clipId]
  );

  const undo = useCallback(() => {
    setHistory((h) => {
      if (h.length === 0 || !clip) return h;
      const prevState = h[h.length - 1];
      setRedoStack((r) => [...r, clip]);
      setClip(prevState);
      api.updateClip(clipId, prevState as unknown as Record<string, unknown>).catch(() => {});
      return h.slice(0, -1);
    });
  }, [clip, clipId]);

  const redo = useCallback(() => {
    setRedoStack((r) => {
      if (r.length === 0 || !clip) return r;
      const nextState = r[r.length - 1];
      setHistory((h) => [...h, clip]);
      setClip(nextState);
      api.updateClip(clipId, nextState as unknown as Record<string, unknown>).catch(() => {});
      return r.slice(0, -1);
    });
  }, [clip, clipId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
        e.preventDefault();
        redo();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undo, redo]);

  // Poll tracking task
  useEffect(() => {
    if (!trackTask || (trackTask.status !== "queued" && trackTask.status !== "running")) return;
    const t = setInterval(async () => {
      const u = await api.getTask(trackTask.id);
      setTrackTask(u);
      if (u.status === "completed") {
        api.getClip(clipId).then(setClip);
      }
    }, 1000);
    return () => clearInterval(t);
  }, [trackTask, clipId]);

  // Poll export task
  useEffect(() => {
    if (!exportTask || (exportTask.status !== "queued" && exportTask.status !== "running")) return;
    const t = setInterval(async () => {
      const u = await api.getTask(exportTask.id);
      setExportTask(u);
      if (u.status === "completed" || u.status === "failed") {
        loadExports();
      }
    }, 1200);
    return () => clearInterval(t);
  }, [exportTask, loadExports]);

  // Live composed video canvas render loop
  useEffect(() => {
    let raf = 0;
    const drawFrame = () => {
      const vid = hiddenVideoRef.current;
      const canvas = liveCanvasRef.current;
      if (vid && canvas && clip && vid.readyState >= 2) {
        const rel = Math.max(0, vid.currentTime - clip.start_sec);
        setPlayheadRel(rel);
        if (vid.currentTime >= clip.end_sec && !vid.paused) {
          vid.pause();
          vid.currentTime = clip.start_sec;
          setPlaying(false);
        }
        // Sync audio preview volume
        vid.muted = Boolean(clip.audio_json.muted);
        vid.volume = Math.max(0, Math.min(1, clip.audio_json.original_volume ?? 1));

        const scale = canvas.width / clip.output_width;
        const targetH = Math.max(120, Math.round(clip.output_height * scale));
        if (canvas.height !== targetH) canvas.height = targetH;

        const ctx = canvas.getContext("2d");
        if (ctx) {
          ctx.save();
          ctx.scale(scale, scale);
          ctx.fillStyle = clip.composition_json.bg_color || "#09090b";
          ctx.fillRect(0, 0, clip.output_width, clip.output_height);
          const fc = interpolateCropClient(
            clip.facecam_crop_json,
            clip.keyframes_json || [],
            "facecam",
            rel
          );
          const gc = interpolateCropClient(
            clip.gameplay_crop_json,
            clip.keyframes_json || [],
            "gameplay",
            rel
          );
          const panels = computeLayoutPanels(
            clip.layout,
            clip.output_width,
            clip.output_height,
            clip.split_ratio,
            clip.composition_json
          );
          for (const p of panels) {
            drawPanelToCanvas(
              ctx,
              vid,
              vid.videoWidth || 1280,
              vid.videoHeight || 720,
              p.role === "facecam" ? fc : gc,
              p,
              p.role === "facecam"
                ? clip.composition_json.facecam_fit || "cover"
                : clip.composition_json.gameplay_fit || "cover",
              clip.composition_json
            );
          }

          // Live subtitle overlay
          if (clip.subtitles_json?.enabled && clip.subtitles_json.segments?.length) {
            const activeSeg = clip.subtitles_json.segments.find(
              (s) => rel >= s.start && rel <= s.end
            );
            if (activeSeg) {
              const sub = clip.subtitles_json;
              const yPos = Math.max(0.14, Math.min(0.86, sub.position_y || 0.72)) * clip.output_height;
              ctx.font = `bold ${sub.font_size || 58}px ${sub.font_family || "Arial"}`;
              ctx.textAlign = "center";
              ctx.textBaseline = "middle";
              if (sub.bg_enabled) {
                const metrics = ctx.measureText(activeSeg.text);
                ctx.fillStyle = sub.bg_color || "#000000";
                ctx.globalAlpha = sub.bg_opacity ?? 0.65;
                ctx.fillRect(
                  clip.output_width / 2 - metrics.width / 2 - 20,
                  yPos - (sub.font_size || 58) * 0.7,
                  metrics.width + 40,
                  (sub.font_size || 58) * 1.4
                );
                ctx.globalAlpha = 1;
              }
              ctx.lineWidth = (sub.outline_width || 4) * 2;
              ctx.strokeStyle = sub.outline_color || "#000000";
              ctx.strokeText(activeSeg.text, clip.output_width / 2, yPos, clip.output_width * 0.88);
              ctx.fillStyle = sub.primary_color || "#FFFFFF";
              ctx.fillText(activeSeg.text, clip.output_width / 2, yPos, clip.output_width * 0.88);
            }
          }
          ctx.restore();
        }
      }
      raf = requestAnimationFrame(drawFrame);
    };
    raf = requestAnimationFrame(drawFrame);
    return () => cancelAnimationFrame(raf);
  }, [clip]);

  if (!clip || !project) {
    return <div className="p-8 text-sm text-zinc-400">Loading editor...</div>;
  }

  const seekRelative = (relSec: number) => {
    const vid = hiddenVideoRef.current;
    if (!vid) return;
    const clamped = Math.max(0, Math.min(clip.end_sec - clip.start_sec, relSec));
    vid.currentTime = clip.start_sec + clamped;
    setPlayheadRel(clamped);
  };

  const togglePlay = () => {
    const vid = hiddenVideoRef.current;
    if (!vid) return;
    if (vid.paused) {
      if (vid.currentTime < clip.start_sec || vid.currentTime >= clip.end_sec) {
        vid.currentTime = clip.start_sec;
      }
      vid.play();
      setPlaying(true);
    } else {
      vid.pause();
      setPlaying(false);
    }
  };

  const stepFrame = (delta: number) => {
    const vid = hiddenVideoRef.current;
    if (!vid) return;
    vid.pause();
    setPlaying(false);
    const step = 1 / Math.max(1, project.fps || 30);
    seekRelative(playheadRel + delta * step);
  };

  const handleSplitAtPlayhead = async () => {
    const splitAbs = Number((clip.start_sec + playheadRel).toFixed(2));
    if (splitAbs <= clip.start_sec + 0.5 || splitAbs >= clip.end_sec - 0.5) return;
    const origEnd = clip.end_sec;
    applyPatch({ end_sec: splitAbs });
    const newClip = await api.createClip(projectId, {
      name: `${clip.name} (Part 2)`,
      start_sec: splitAbs,
      end_sec: origEnd,
      layout: clip.layout,
      aspect_ratio: clip.aspect_ratio,
      output_width: clip.output_width,
      output_height: clip.output_height,
      split_preset: clip.split_preset,
      split_ratio: clip.split_ratio,
    });
    router.push(`/projects/${projectId}/editor/${newClip.id}`);
  };

  const handleAddKeyframe = async (target: "facecam" | "gameplay") => {
    const crop = target === "facecam" ? clip.facecam_crop_json : clip.gameplay_crop_json;
    const updated = await api.addKeyframe(clip.id, {
      time_sec: Number(playheadRel.toFixed(2)),
      target,
      crop: crop as unknown as Record<string, number>,
      interpolation: "linear",
    });
    setClip(updated);
  };

  const handleDeleteKeyframe = async (kfId: string) => {
    const updated = await api.deleteKeyframe(clip.id, kfId);
    setClip(updated);
  };

  const handleRunTracking = async () => {
    const t = await api.trackClip(clip.id);
    setTrackTask(t);
  };

  const handleGenerateSubtitles = async (preset?: string) => {
    setSubBusy(true);
    try {
      const updated = await api.generateSubtitles(clip.id, 4, preset || clip.subtitles_json.preset);
      setClip(updated);
    } finally {
      setSubBusy(false);
    }
  };

  const handleExport = async () => {
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }
    await api.updateClip(clip.id, {
      name: clip.name,
      start_sec: clip.start_sec,
      end_sec: clip.end_sec,
      layout: clip.layout,
      aspect_ratio: clip.aspect_ratio,
      output_width: clip.output_width,
      output_height: clip.output_height,
      split_preset: clip.split_preset,
      split_ratio: clip.split_ratio,
      facecam_crop_json: clip.facecam_crop_json,
      gameplay_crop_json: clip.gameplay_crop_json,
      composition_json: clip.composition_json,
      keyframes_json: clip.keyframes_json,
      subtitles_json: clip.subtitles_json,
      audio_json: clip.audio_json,
    });
    setSaveState("saved");

    const res = await api.exportClip(clip.id, {
      preset: exportPreset,
      width: exportPreset === "custom" ? customW : undefined,
      height: exportPreset === "custom" ? customH : undefined,
      fps: exportPreset === "custom" ? customFps : undefined,
      bitrate: exportPreset === "custom" ? customBitrate : undefined,
      codec: exportCodec,
      use_hw_accel: useHwAccel,
    });
    setExportTask(res.task);
    loadExports();
  };

  const isUpscaling =
    (exportPreset === "ultra" && (project.width < 1920 || project.height < 1080)) ||
    (exportPreset === "custom" && customW > project.width);

  return (
    <div className="p-6 max-w-[1440px] mx-auto space-y-5">
      {/* Hidden source video driving real-time canvas preview */}
      <video
        ref={hiddenVideoRef}
        src={`${API_BASE}/api/media/video/${projectId}`}
        preload="auto"
        crossOrigin="anonymous"
        onLoadedMetadata={() => seekRelative(0)}
        className="hidden"
      />

      {/* Editor Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 bg-panel border border-borderSubtle rounded-2xl px-5 py-3.5">
        <div className="flex items-center gap-3">
          <Link
            href={`/projects/${projectId}`}
            className="p-2 rounded-lg bg-zinc-900 border border-zinc-800 hover:bg-zinc-800 text-zinc-300"
          >
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <input
            value={clip.name}
            onChange={(e) => applyPatch({ name: e.target.value })}
            className="bg-transparent text-base font-bold text-white border-b border-transparent focus:border-violet-500 focus:outline-none px-1"
          />
          <span
            className={`text-[11px] px-2 py-0.5 rounded-full ${
              saveState === "saved"
                ? "bg-emerald-950/60 text-emerald-300"
                : saveState === "saving"
                ? "bg-amber-950/60 text-amber-300"
                : "bg-red-950/60 text-red-300"
            }`}
          >
            {saveState === "saved" ? "Autosaved" : saveState === "saving" ? "Saving..." : "Save error"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={undo}
            disabled={history.length === 0}
            className="p-2 rounded-lg bg-zinc-900 border border-zinc-800 disabled:opacity-35 text-zinc-300"
            title="Undo (Ctrl+Z)"
          >
            <Undo2 className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={redo}
            disabled={redoStack.length === 0}
            className="p-2 rounded-lg bg-zinc-900 border border-zinc-800 disabled:opacity-35 text-zinc-300"
            title="Redo (Ctrl+Y)"
          >
            <Redo2 className="w-4 h-4" />
          </button>

          <div className="flex bg-zinc-950 p-1 rounded-xl border border-zinc-800 ml-2">
            {(
              [
                { id: "crop", label: "Layout & Crop", icon: Crop },
                { id: "timeline", label: "Timeline & Tracking", icon: Film },
                { id: "subtitles", label: "Subtitles", icon: Captions },
                { id: "audio", label: "Audio", icon: Volume2 },
                { id: "export", label: "Export MP4", icon: Rocket },
              ] as const
            ).map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 transition ${
                    tab === item.id
                      ? "bg-violet-600 text-white"
                      : "text-zinc-400 hover:text-white"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" /> {item.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Tab 1: Layout Selection + Interactive Dual Crop Editor */}
      {tab === "crop" && (
        <div className="space-y-5">
          <LayoutSelector
            layout={clip.layout}
            aspectRatio={clip.aspect_ratio}
            outputWidth={clip.output_width}
            outputHeight={clip.output_height}
            onSelectLayout={(layout) => applyPatch({ layout })}
            onSelectAspect={(ratio, w, h) => {
              const dim = resolveOutputDimensions(ratio, w, h);
              applyPatch({
                aspect_ratio: ratio,
                output_width: dim.width,
                output_height: dim.height,
              });
            }}
          />
          <CropEditor clip={clip} onChange={(patch) => applyPatch(patch)} />
        </div>
      )}

      {/* Tab 2+: Live Composed Player + Specific Tool Panel */}
      {tab !== "crop" && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Live Composed Preview Player */}
            <div className="lg:col-span-5 bg-panel border border-borderSubtle rounded-2xl p-4 flex flex-col items-center justify-center">
              <div className="text-xs font-semibold text-zinc-300 mb-2">
                Live Composed Preview ({clip.output_width}×{clip.output_height})
              </div>
              <canvas
                ref={liveCanvasRef}
                width={300}
                height={533}
                className="max-h-[500px] w-auto rounded-xl border border-zinc-800 bg-black shadow-2xl"
              />
            </div>

            {/* Right Panel per Tab */}
            <div className="lg:col-span-7 space-y-4">
              {tab === "timeline" && (
                <div className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <h2 className="text-base font-bold text-white">
                        Dynamic Crop Tracking & Keyframes
                      </h2>
                      <p className="text-xs text-zinc-400">
                        Track facecam & gameplay changes across the clip and
                        add keyframes without overriding your manual choices.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={handleRunTracking}
                      disabled={trackTask?.status === "running"}
                      className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-xs font-semibold text-white inline-flex items-center gap-1.5"
                    >
                      {trackTask?.status === "running" ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Sparkles className="w-3.5 h-3.5" />
                      )}
                      Run Dynamic Tracking
                    </button>
                  </div>

                  {trackTask && (
                    <div className="text-xs text-zinc-300 bg-zinc-900 rounded-xl p-3 border border-zinc-800">
                      {trackTask.stage}: {trackTask.progress}% — {trackTask.message}
                    </div>
                  )}

                  {(clip.tracking_warnings_json || []).length > 0 && (
                    <div className="bg-amber-950/30 border border-amber-500/40 rounded-xl p-4 space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="text-xs font-semibold text-amber-300 flex items-center gap-1.5">
                          <AlertTriangle className="w-4 h-4" />
                          {clip.tracking_warnings_json.length} Tracking
                          Confidence Warning(s)
                        </div>
                        <button
                          type="button"
                          onClick={async () => {
                            const updated = await api.acceptTrackingSuggestions(clip.id);
                            setClip(updated);
                          }}
                          className="px-2.5 py-1 rounded-lg bg-amber-600 hover:bg-amber-500 text-[11px] font-semibold text-white"
                        >
                          Accept Suggested Keyframes
                        </button>
                      </div>
                      <div className="space-y-1 max-h-32 overflow-y-auto text-xs text-amber-100/80">
                        {clip.tracking_warnings_json.map((w, i) => (
                          <div
                            key={i}
                            className="flex items-center justify-between py-1 border-b border-amber-500/20"
                          >
                            <span>{w.message}</span>
                            <button
                              type="button"
                              onClick={() => seekRelative(w.time_sec)}
                              className="text-amber-300 hover:underline ml-2 shrink-0"
                            >
                              Jump ({w.time_sec}s)
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="space-y-2">
                    <div className="text-xs font-semibold text-zinc-300">
                      Active Keyframes ({(clip.keyframes_json || []).length})
                    </div>
                    {(clip.keyframes_json || []).length === 0 ? (
                      <div className="text-xs text-zinc-500 py-4 border border-dashed border-zinc-800 rounded-xl text-center">
                        Move playhead below and click &ldquo;+ KF&rdquo; on
                        Facecam or Gameplay track to animate crop positions.
                      </div>
                    ) : (
                      <div className="space-y-1.5 max-h-56 overflow-y-auto">
                        {clip.keyframes_json.map((kf) => (
                          <div
                            key={kf.id}
                            className="flex items-center justify-between px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-xs"
                          >
                            <button
                              type="button"
                              onClick={() => seekRelative(kf.time_sec)}
                              className="text-left flex items-center gap-2"
                            >
                              <span
                                className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                                  kf.target === "facecam"
                                    ? "bg-violet-600 text-white"
                                    : "bg-cyan-600 text-black"
                                }`}
                              >
                                {kf.target}
                              </span>
                              <span className="font-mono text-white">
                                {kf.time_sec.toFixed(2)}s
                              </span>
                              <span className="text-zinc-400">
                                x:{Math.round(kf.crop.x * 100)}% y:{Math.round(kf.crop.y * 100)}% z:{kf.crop.zoom}×
                              </span>
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteKeyframe(kf.id)}
                              className="text-zinc-500 hover:text-red-400"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {tab === "subtitles" && (
                <div className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-base font-bold text-white">
                        AI Subtitle Generator & Style Studio
                      </h2>
                      <p className="text-xs text-zinc-400">
                        Word-level synchronized captions burned directly into
                        the final export.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleGenerateSubtitles()}
                      disabled={subBusy}
                      className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-xs font-semibold text-white inline-flex items-center gap-1.5"
                    >
                      {subBusy ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Sparkles className="w-3.5 h-3.5" />
                      )}
                      Generate AI Subtitles
                    </button>
                  </div>

                  {/* 6 Subtitle Presets */}
                  <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
                    {SUB_PRESETS.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => {
                          const stylePatch = SUB_PRESET_STYLES[p.id] || {};
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              preset: p.id,
                              ...stylePatch,
                            },
                          });
                        }}
                        className={`px-2 py-2 rounded-xl text-[11px] font-medium border ${
                          clip.subtitles_json.preset === p.id
                            ? "bg-violet-600/20 border-violet-500 text-white"
                            : "bg-zinc-900 border-zinc-800 text-zinc-400"
                        }`}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div>
                      <label className="text-zinc-400 block mb-1">Font</label>
                      <select
                        value={clip.subtitles_json.font_family}
                        onChange={(e) =>
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              font_family: e.target.value,
                            },
                          })
                        }
                        className="w-full px-2 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-white"
                      >
                        <option value="Arial">Arial</option>
                        <option value="Impact">Impact</option>
                        <option value="Verdana">Verdana</option>
                        <option value="Segoe UI">Segoe UI</option>
                      </select>
                    </div>
                    <div>
                      <label className="text-zinc-400 block mb-1">
                        Size ({clip.subtitles_json.font_size}px)
                      </label>
                      <input
                        type="range"
                        min={28}
                        max={96}
                        value={clip.subtitles_json.font_size}
                        onChange={(e) =>
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              font_size: Number(e.target.value),
                            },
                          })
                        }
                        className="w-full accent-violet-500"
                      />
                    </div>
                    <div>
                      <label className="text-zinc-400 block mb-1">Text Color</label>
                      <input
                        type="color"
                        value={clip.subtitles_json.primary_color}
                        onChange={(e) =>
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              primary_color: e.target.value,
                            },
                          })
                        }
                        className="w-full h-8 rounded bg-zinc-900 border border-zinc-800"
                      />
                    </div>
                    <div>
                      <label className="text-zinc-400 block mb-1">Highlight</label>
                      <input
                        type="color"
                        value={clip.subtitles_json.highlight_color}
                        onChange={(e) =>
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              highlight_color: e.target.value,
                            },
                          })
                        }
                        className="w-full h-8 rounded bg-zinc-900 border border-zinc-800"
                      />
                    </div>
                    <div>
                      <label className="text-zinc-400 block mb-1">
                        Y Position ({Math.round(clip.subtitles_json.position_y * 100)}%)
                      </label>
                      <input
                        type="range"
                        min={0.15}
                        max={0.88}
                        step={0.02}
                        value={clip.subtitles_json.position_y}
                        onChange={(e) =>
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              position_y: Number(e.target.value),
                            },
                          })
                        }
                        className="w-full accent-violet-500"
                      />
                    </div>
                    <div className="flex items-center gap-2 pt-4">
                      <input
                        id="subbg"
                        type="checkbox"
                        checked={clip.subtitles_json.bg_enabled}
                        onChange={(e) =>
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              bg_enabled: e.target.checked,
                            },
                          })
                        }
                      />
                      <label htmlFor="subbg">Background Box</label>
                    </div>
                    <div className="flex items-center gap-2 pt-4">
                      <input
                        id="subsafe"
                        type="checkbox"
                        checked={clip.subtitles_json.safe_area}
                        onChange={(e) =>
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              safe_area: e.target.checked,
                            },
                          })
                        }
                      />
                      <label htmlFor="subsafe">Safe Area</label>
                    </div>
                    <div className="flex items-center gap-2 pt-4">
                      <input
                        id="suben"
                        type="checkbox"
                        checked={clip.subtitles_json.enabled}
                        onChange={(e) =>
                          applyPatch({
                            subtitles_json: {
                              ...clip.subtitles_json,
                              enabled: e.target.checked,
                            },
                          })
                        }
                      />
                      <label htmlFor="suben">Enabled</label>
                    </div>
                  </div>

                  {/* Manual Caption Segment Editing */}
                  <div className="space-y-2 max-h-56 overflow-y-auto pt-2 border-t border-zinc-800">
                    <div className="flex items-center justify-between text-xs pb-1">
                      <span className="text-zinc-400 font-medium">
                        Caption Lines ({(clip.subtitles_json.segments || []).length})
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          const segs = [...(clip.subtitles_json.segments || [])];
                          const clipDur = Math.max(1, clip.end_sec - clip.start_sec);
                          const start = Math.min(clipDur - 0.5, Number(playheadRel.toFixed(2)));
                          const end = Math.min(clipDur, Number((start + 2.0).toFixed(2)));
                          segs.push({
                            id: `cap_${Date.now()}`,
                            start,
                            end,
                            text: "New caption",
                            words: [
                              { word: "New", start, end: (start + end) / 2 },
                              { word: "caption", start: (start + end) / 2, end },
                            ],
                          });
                          segs.sort((a, b) => a.start - b.start);
                          applyPatch({
                            subtitles_json: { ...clip.subtitles_json, enabled: true, segments: segs },
                          });
                        }}
                        className="px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200"
                      >
                        + Add Caption
                      </button>
                    </div>
                    {(clip.subtitles_json.segments || []).map((seg, idx) => (
                      <div key={seg.id} className="flex items-center gap-2 text-xs">
                        <span className="font-mono text-zinc-500 w-24 shrink-0">
                          {seg.start.toFixed(1)}–{seg.end.toFixed(1)}s
                        </span>
                        <input
                          value={seg.text}
                          onChange={(e) => {
                            const newText = e.target.value;
                            const tokens = newText.trim().split(/\s+/).filter(Boolean);
                            const oldWords = seg.words || [];
                            let nextWords = oldWords;
                            if (tokens.length === 0) {
                              nextWords = [];
                            } else if (tokens.length === oldWords.length) {
                              nextWords = tokens.map((tok, wi) => ({
                                word: tok,
                                start: oldWords[wi].start,
                                end: oldWords[wi].end,
                              }));
                            } else {
                              const span = Math.max(0.15, seg.end - seg.start);
                              const dt = span / tokens.length;
                              nextWords = tokens.map((tok, wi) => ({
                                word: tok,
                                start: Number((seg.start + wi * dt).toFixed(3)),
                                end: Number((seg.start + (wi + 1) * dt).toFixed(3)),
                              }));
                            }
                            const segs = [...clip.subtitles_json.segments];
                            segs[idx] = { ...seg, text: newText, words: nextWords };
                            applyPatch({
                              subtitles_json: {
                                ...clip.subtitles_json,
                                segments: segs,
                              },
                            });
                          }}
                          className="flex-1 px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-white"
                        />
                        <button
                          type="button"
                          onClick={() => {
                            const segs = clip.subtitles_json.segments.filter((_, i) => i !== idx);
                            applyPatch({
                              subtitles_json: { ...clip.subtitles_json, segments: segs },
                            });
                          }}
                          className="p-1.5 rounded-lg text-zinc-500 hover:text-red-400"
                          title="Delete caption line"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {tab === "audio" && (
                <div className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-5 text-xs">
                  <div className="flex items-center justify-between">
                    <h2 className="text-base font-bold text-white flex items-center gap-2">
                      <Sliders className="w-4 h-4 text-emerald-400" /> Audio
                      Mixer & Effects
                    </h2>
                    <button
                      type="button"
                      onClick={() =>
                        applyPatch({
                          audio_json: {
                            ...clip.audio_json,
                            muted: !clip.audio_json.muted,
                          },
                        })
                      }
                      className={`px-3 py-1.5 rounded-lg font-medium inline-flex items-center gap-1.5 ${
                        clip.audio_json.muted
                          ? "bg-red-600/30 text-red-200 border border-red-500/40"
                          : "bg-zinc-900 text-zinc-200 border border-zinc-800"
                      }`}
                    >
                      {clip.audio_json.muted ? (
                        <VolumeX className="w-3.5 h-3.5" />
                      ) : (
                        <Volume2 className="w-3.5 h-3.5" />
                      )}
                      {clip.audio_json.muted ? "Original Muted" : "Mute Original"}
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="text-zinc-400 block mb-1">
                        Original Volume (
                        {Math.round((clip.audio_json.original_volume ?? 1) * 100)}
                        %)
                      </label>
                      <input
                        type="range"
                        min={0}
                        max={2}
                        step={0.05}
                        value={clip.audio_json.original_volume ?? 1}
                        onChange={(e) =>
                          applyPatch({
                            audio_json: {
                              ...clip.audio_json,
                              original_volume: Number(e.target.value),
                            },
                          })
                        }
                        className="w-full accent-emerald-500"
                      />
                    </div>
                    <div>
                      <label className="text-zinc-400 block mb-1">
                        Sync Offset ({clip.audio_json.sync_offset_ms || 0} ms)
                      </label>
                      <input
                        type="range"
                        min={-500}
                        max={500}
                        step={25}
                        value={clip.audio_json.sync_offset_ms || 0}
                        onChange={(e) =>
                          applyPatch({
                            audio_json: {
                              ...clip.audio_json,
                              sync_offset_ms: Number(e.target.value),
                            },
                          })
                        }
                        className="w-full accent-emerald-500"
                      />
                    </div>
                    <div>
                      <label className="text-zinc-400 block mb-1">
                        Fade In ({clip.audio_json.fade_in_sec || 0}s)
                      </label>
                      <input
                        type="range"
                        min={0}
                        max={3}
                        step={0.1}
                        value={clip.audio_json.fade_in_sec || 0}
                        onChange={(e) =>
                          applyPatch({
                            audio_json: {
                              ...clip.audio_json,
                              fade_in_sec: Number(e.target.value),
                            },
                          })
                        }
                        className="w-full accent-emerald-500"
                      />
                    </div>
                    <div>
                      <label className="text-zinc-400 block mb-1">
                        Fade Out ({clip.audio_json.fade_out_sec || 0}s)
                      </label>
                      <input
                        type="range"
                        min={0}
                        max={3}
                        step={0.1}
                        value={clip.audio_json.fade_out_sec || 0}
                        onChange={(e) =>
                          applyPatch({
                            audio_json: {
                              ...clip.audio_json,
                              fade_out_sec: Number(e.target.value),
                            },
                          })
                        }
                        className="w-full accent-emerald-500"
                      />
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <input
                      id="noisered"
                      type="checkbox"
                      checked={Boolean(clip.audio_json.noise_reduction)}
                      onChange={(e) =>
                        applyPatch({
                          audio_json: {
                            ...clip.audio_json,
                            noise_reduction: e.target.checked,
                          },
                        })
                      }
                    />
                    <label htmlFor="noisered">
                      Enable FFmpeg Noise Reduction (afftdn)
                    </label>
                  </div>

                  <div className="pt-3 border-t border-zinc-800 space-y-3">
                    <div className="font-semibold text-white flex items-center gap-2">
                      <Music className="w-4 h-4 text-violet-400" /> Optional
                      Background Music
                    </div>
                    <div className="flex flex-wrap items-center gap-3">
                      <label className="px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-700 hover:border-violet-500 cursor-pointer text-zinc-200">
                        Upload Audio (MP3/WAV/M4A)
                        <input
                          type="file"
                          accept=".mp3,.wav,.aac,.ogg,.m4a,.flac"
                          className="hidden"
                          onChange={async (e) => {
                            const f = e.target.files?.[0];
                            if (!f) return;
                            const u = await api.uploadBackgroundMusic(clip.id, f);
                            setClip(u);
                          }}
                        />
                      </label>
                      {clip.audio_json.music_filename && (
                        <>
                          <span className="text-emerald-400">
                            {clip.audio_json.music_filename}
                          </span>
                          <button
                            type="button"
                            onClick={async () => {
                              const u = await api.deleteBackgroundMusic(clip.id);
                              setClip(u);
                            }}
                            className="text-red-400 hover:underline"
                          >
                            Remove
                          </button>
                        </>
                      )}
                    </div>
                    {clip.audio_json.music_filename && (
                      <div>
                        <label className="text-zinc-400 block mb-1">
                          Music Volume (
                          {Math.round((clip.audio_json.music_volume ?? 0.25) * 100)}
                          %)
                        </label>
                        <input
                          type="range"
                          min={0}
                          max={1}
                          step={0.05}
                          value={clip.audio_json.music_volume ?? 0.25}
                          onChange={(e) =>
                            applyPatch({
                              audio_json: {
                                ...clip.audio_json,
                                music_volume: Number(e.target.value),
                              },
                            })
                          }
                          className="w-full accent-violet-500"
                        />
                      </div>
                    )}
                  </div>
                </div>
              )}

              {tab === "export" && (
                <div className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-4 text-xs">
                  <h2 className="text-base font-bold text-white">
                    Final Video Quality & Export Studio
                  </h2>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {[
                      { id: "standard", label: "Standard", sub: "1080×1920 • 30fps" },
                      { id: "high", label: "High Quality", sub: "1080×1920 • 60fps" },
                      { id: "ultra", label: "Ultra Quality", sub: "1440×2560 • High" },
                      { id: "custom", label: "Custom", sub: "Manual settings" },
                    ].map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => setExportPreset(p.id)}
                        className={`p-3 rounded-xl border text-left ${
                          exportPreset === p.id
                            ? "bg-violet-600/20 border-violet-500 text-white"
                            : "bg-zinc-900 border-zinc-800 text-zinc-400"
                        }`}
                      >
                        <div className="font-semibold">{p.label}</div>
                        <div className="text-[10px] text-zinc-400 mt-0.5">{p.sub}</div>
                      </button>
                    ))}
                  </div>

                  {exportPreset === "custom" && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                      <div>
                        <label className="text-zinc-400 block mb-1">Width</label>
                        <input
                          type="number"
                          value={customW}
                          onChange={(e) => setCustomW(Number(e.target.value))}
                          className="w-full px-2 py-1.5 rounded bg-zinc-900 border border-zinc-800 text-white"
                        />
                      </div>
                      <div>
                        <label className="text-zinc-400 block mb-1">Height</label>
                        <input
                          type="number"
                          value={customH}
                          onChange={(e) => setCustomH(Number(e.target.value))}
                          className="w-full px-2 py-1.5 rounded bg-zinc-900 border border-zinc-800 text-white"
                        />
                      </div>
                      <div>
                        <label className="text-zinc-400 block mb-1">FPS</label>
                        <input
                          type="number"
                          value={customFps}
                          onChange={(e) => setCustomFps(Number(e.target.value))}
                          className="w-full px-2 py-1.5 rounded bg-zinc-900 border border-zinc-800 text-white"
                        />
                      </div>
                      <div>
                        <label className="text-zinc-400 block mb-1">Bitrate</label>
                        <input
                          value={customBitrate}
                          onChange={(e) => setCustomBitrate(e.target.value)}
                          className="w-full px-2 py-1.5 rounded bg-zinc-900 border border-zinc-800 text-white"
                        />
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-4">
                    <div>
                      <label className="text-zinc-400 mr-2">Codec:</label>
                      <select
                        value={exportCodec}
                        onChange={(e) => setExportCodec(e.target.value)}
                        className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-white"
                      >
                        <option value="h264">H.264 (MP4 Universal)</option>
                        <option value="h265">H.265 / HEVC</option>
                      </select>
                    </div>
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={useHwAccel}
                        onChange={(e) => setUseHwAccel(e.target.checked)}
                      />
                      Hardware Acceleration (auto-fallback to libx264)
                    </label>
                  </div>

                  {isUpscaling && (
                    <div className="p-3 rounded-xl bg-amber-950/30 border border-amber-500/40 text-amber-200">
                      Note: Selected output resolution exceeds source resolution ({project.width}×{project.height}). Scaling preserves crispness but does not restore missing source detail.
                    </div>
                  )}

                  <button
                    type="button"
                    onClick={handleExport}
                    disabled={exportTask?.status === "running"}
                    className="w-full py-3 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 disabled:opacity-40 text-sm font-semibold text-white flex items-center justify-center gap-2"
                  >
                    {exportTask?.status === "running" ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Rocket className="w-4 h-4" />
                    )}
                    {exportTask?.status === "running"
                      ? `Rendering (${exportTask.progress}%)...`
                      : "Render Final MP4"}
                  </button>

                  {exportTask && (
                    <div className="space-y-1">
                      <div className="flex justify-between">
                        <span>{exportTask.stage}</span>
                        <span className="text-violet-400 font-semibold">
                          {exportTask.progress}%
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-zinc-800 overflow-hidden">
                        <div
                          className="h-full bg-gradient-to-r from-violet-600 to-blue-500"
                          style={{ width: `${exportTask.progress}%` }}
                        />
                      </div>
                      {exportTask.error_message && (
                        <div className="text-red-400">{exportTask.error_message}</div>
                      )}
                    </div>
                  )}

                  {/* Export History */}
                  <div className="space-y-2 pt-3 border-t border-zinc-800">
                    <div className="font-semibold text-white">
                      Rendered Exports ({exportsList.length})
                    </div>
                    {exportsList.map((ex) => (
                      <div
                        key={ex.id}
                        className="p-3 rounded-xl bg-zinc-900 border border-zinc-800 space-y-2"
                      >
                        <div className="flex items-center justify-between">
                          <div>
                            <span className="font-semibold text-white">
                              {ex.preset.toUpperCase()} • {ex.resolution}
                            </span>{" "}
                            <span className="text-zinc-400">
                              ({ex.codec} {ex.hw_accel_used || ""} •{" "}
                              {formatBytes(ex.file_size_bytes)})
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            <span
                              className={`px-2 py-0.5 rounded text-[10px] ${
                                ex.status === "completed"
                                  ? "bg-emerald-950 text-emerald-300"
                                  : "bg-zinc-800 text-zinc-300"
                              }`}
                            >
                              {ex.status}
                            </span>
                            {ex.download_url && (
                              <a
                                href={mediaUrl(ex.download_url)}
                                download
                                className="px-3 py-1 rounded-lg bg-violet-600 hover:bg-violet-500 text-white inline-flex items-center gap-1"
                              >
                                <Download className="w-3.5 h-3.5" /> Download MP4
                              </a>
                            )}
                          </div>
                        </div>
                        {ex.stream_url && (
                          <video
                            controls
                            preload="metadata"
                            className="w-full max-h-60 rounded-lg bg-black"
                            src={mediaUrl(ex.stream_url)}
                          />
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          <TimelineEditor
            clip={clip}
            projectId={projectId}
            projectDuration={project.duration_sec}
            fps={project.fps || 30}
            playheadSec={playheadRel}
            playing={playing}
            onTogglePlay={togglePlay}
            onSeek={seekRelative}
            onStepFrame={stepFrame}
            onUpdateClip={(p) => applyPatch(p)}
            onSplitAtPlayhead={handleSplitAtPlayhead}
            onAddKeyframe={handleAddKeyframe}
            onDeleteKeyframe={handleDeleteKeyframe}
          />
        </div>
      )}
    </div>
  );
}
