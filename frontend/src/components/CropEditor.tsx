"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Maximize2,
  RefreshCw,
  RotateCcw,
  Sliders,
  Sparkles,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api, mediaUrl } from "@/lib/api";
import {
  computeEffectiveCrop,
  computeLayoutPanels,
  drawPanelToCanvas,
} from "@/lib/layoutMath";
import type { ClipProject, CompositionConfig, CropBox } from "@/lib/types";

type Role = "facecam" | "gameplay";
type Handle =
  | "move"
  | "nw"
  | "ne"
  | "sw"
  | "se"
  | "n"
  | "s"
  | "e"
  | "w";

const DEFAULT_FACECAM: CropBox = {
  x: 0.02,
  y: 0.04,
  w: 0.24,
  h: 0.28,
  zoom: 1.0,
  pan_x: 0.0,
  pan_y: 0.0,
};

const DEFAULT_GAMEPLAY: CropBox = {
  x: 0.2,
  y: 0.0,
  w: 0.6,
  h: 1.0,
  zoom: 1.0,
  pan_x: 0.0,
  pan_y: 0.0,
};

const SPLIT_PRESETS: { label: string; ratio: number }[] = [
  { label: "50/50", ratio: 0.5 },
  { label: "40/60", ratio: 0.4 },
  { label: "60/40", ratio: 0.6 },
  { label: "35/65", ratio: 0.35 },
  { label: "65/35", ratio: 0.65 },
];

export default function CropEditor({
  clip,
  onChange,
}: {
  clip: ClipProject;
  onChange: (patch: Partial<ClipProject>) => void;
}) {
  const stageRef = useRef<HTMLDivElement>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const facePreviewRef = useRef<HTMLCanvasElement>(null);
  const gamePreviewRef = useRef<HTMLCanvasElement>(null);
  const compPreviewRef = useRef<HTMLCanvasElement>(null);

  const [frameUrl, setFrameUrl] = useState<string | null>(null);
  const [srcDim, setSrcDim] = useState({ w: 1280, h: 720 });
  const [sampleTs, setSampleTs] = useState(
    (clip.start_sec + clip.end_sec) / 2
  );
  const [activeRole, setActiveRole] = useState<Role>("facecam");
  const [detecting, setDetecting] = useState(false);
  const [ffmpegPreviewUrl, setFfmpegPreviewUrl] = useState<string | null>(null);
  const [renderingFfmpeg, setRenderingFfmpeg] = useState(false);

  const dragRef = useRef<{
    role: Role;
    handle: Handle;
    startX: number;
    startY: number;
    orig: CropBox;
  } | null>(null);

  const runDetection = async (apply: boolean) => {
    setDetecting(true);
    try {
      const res = await api.detectRegions(clip.id, sampleTs, apply);
      setFrameUrl(mediaUrl(res.frame_url));
      setSrcDim({ w: res.source_width || 1280, h: res.source_height || 720 });
      if (apply) {
        onChange({
          facecam_crop_json: res.facecam_crop as unknown as CropBox,
          gameplay_crop_json: res.gameplay_crop as unknown as CropBox,
        });
      }
    } finally {
      setDetecting(false);
    }
  };

  useEffect(() => {
    runDetection(false);
  }, [clip.id]);

  // Draw the 3 synchronized live previews whenever frame or crops/composition change
  const redrawPreviews = () => {
    const img = imgRef.current;
    if (!img || !img.complete || img.naturalWidth === 0) return;

    const sw = img.naturalWidth;
    const sh = img.naturalHeight;

    // 1. Facecam individual preview
    if (facePreviewRef.current) {
      const c = facePreviewRef.current;
      const ctx = c.getContext("2d");
      if (ctx) {
        ctx.clearRect(0, 0, c.width, c.height);
        const eff = computeEffectiveCrop(clip.facecam_crop_json, sw, sh);
        ctx.drawImage(img, eff.sx, eff.sy, eff.sw, eff.sh, 0, 0, c.width, c.height);
      }
    }

    // 2. Gameplay individual preview
    if (gamePreviewRef.current) {
      const c = gamePreviewRef.current;
      const ctx = c.getContext("2d");
      if (ctx) {
        ctx.clearRect(0, 0, c.width, c.height);
        const eff = computeEffectiveCrop(clip.gameplay_crop_json, sw, sh);
        ctx.drawImage(img, eff.sx, eff.sy, eff.sw, eff.sh, 0, 0, c.width, c.height);
      }
    }

    // 3. Combined live composition preview
    if (compPreviewRef.current) {
      const c = compPreviewRef.current;
      const scale = c.width / clip.output_width;
      c.height = Math.max(120, Math.round(clip.output_height * scale));
      const ctx = c.getContext("2d");
      if (ctx) {
        ctx.save();
        ctx.scale(scale, scale);
        ctx.fillStyle = clip.composition_json.bg_color || "#09090b";
        ctx.fillRect(0, 0, clip.output_width, clip.output_height);
        if ((clip.composition_json.bg_blur || 0) > 0) {
          ctx.filter = `blur(${Math.min(20, clip.composition_json.bg_blur)}px)`;
          ctx.drawImage(img, 0, 0, clip.output_width, clip.output_height);
          ctx.filter = "none";
        }
        const panels = computeLayoutPanels(
          clip.layout,
          clip.output_width,
          clip.output_height,
          clip.split_ratio,
          clip.composition_json
        );
        for (const p of panels) {
          const crop =
            p.role === "facecam"
              ? clip.facecam_crop_json
              : clip.gameplay_crop_json;
          const fit =
            p.role === "facecam"
              ? clip.composition_json.facecam_fit || "cover"
              : clip.composition_json.gameplay_fit || "cover";
          drawPanelToCanvas(
            ctx,
            img,
            sw,
            sh,
            crop,
            p,
            fit,
            clip.composition_json
          );
        }
        ctx.restore();
      }
    }
  };

  useEffect(() => {
    redrawPreviews();
  }, [
    frameUrl,
    clip.layout,
    clip.aspect_ratio,
    clip.output_width,
    clip.output_height,
    clip.split_ratio,
    clip.facecam_crop_json,
    clip.gameplay_crop_json,
    clip.composition_json,
  ]);

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      const d = dragRef.current;
      const stage = stageRef.current;
      if (!d || !stage) return;

      const rect = stage.getBoundingClientRect();
      const dx = (e.clientX - d.startX) / rect.width;
      const dy = (e.clientY - d.startY) / rect.height;

      let { x, y, w, h } = d.orig;
      const minSize = 0.08;

      if (d.handle === "move") {
        x = Math.max(0, Math.min(1 - w, x + dx));
        y = Math.max(0, Math.min(1 - h, y + dy));
      } else {
        if (d.handle.includes("w")) {
          const nx = Math.max(0, Math.min(x + w - minSize, x + dx));
          w = w + (x - nx);
          x = nx;
        }
        if (d.handle.includes("e")) {
          w = Math.max(minSize, Math.min(1 - x, w + dx));
        }
        if (d.handle.includes("n")) {
          const ny = Math.max(0, Math.min(y + h - minSize, y + dy));
          h = h + (y - ny);
          y = ny;
        }
        if (d.handle.includes("s")) {
          h = Math.max(minSize, Math.min(1 - y, h + dy));
        }
      }

      const updated: CropBox = {
        ...d.orig,
        x: Number(x.toFixed(4)),
        y: Number(y.toFixed(4)),
        w: Number(w.toFixed(4)),
        h: Number(h.toFixed(4)),
      };
      if (d.role === "facecam") {
        onChange({ facecam_crop_json: updated });
      } else {
        onChange({ gameplay_crop_json: updated });
      }
    };

    const onUp = () => {
      dragRef.current = null;
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, [onChange]);

  const startDrag = (role: Role, handle: Handle, e: React.PointerEvent) => {
    e.stopPropagation();
    e.preventDefault();
    setActiveRole(role);
    dragRef.current = {
      role,
      handle,
      startX: e.clientX,
      startY: e.clientY,
      orig:
        role === "facecam"
          ? { ...clip.facecam_crop_json }
          : { ...clip.gameplay_crop_json },
    };
  };

  const activeCrop =
    activeRole === "facecam" ? clip.facecam_crop_json : clip.gameplay_crop_json;

  const updateActiveCrop = (patch: Partial<CropBox>) => {
    const merged = { ...activeCrop, ...patch };
    merged.w = Math.max(0.06, Math.min(1, merged.w));
    merged.h = Math.max(0.06, Math.min(1, merged.h));
    merged.x = Math.max(0, Math.min(1 - merged.w, merged.x));
    merged.y = Math.max(0, Math.min(1 - merged.h, merged.y));
    merged.zoom = Math.max(1, Math.min(4, merged.zoom));
    if (activeRole === "facecam") {
      onChange({ facecam_crop_json: merged });
    } else {
      onChange({ gameplay_crop_json: merged });
    }
  };

  const updateComposition = (patch: Partial<CompositionConfig>) => {
    onChange({ composition_json: { ...clip.composition_json, ...patch } });
  };

  const verifyWithFfmpeg = async () => {
    setRenderingFfmpeg(true);
    try {
      const res = await api.previewClipFrame(clip.id, {
        timestamp_sec: sampleTs,
        layout: clip.layout,
        aspect_ratio: clip.aspect_ratio,
        output_width: clip.output_width,
        output_height: clip.output_height,
        split_ratio: clip.split_ratio,
        facecam_crop: clip.facecam_crop_json,
        gameplay_crop: clip.gameplay_crop_json,
        composition: clip.composition_json,
      });
      setFfmpegPreviewUrl(`${mediaUrl(res.preview_url)}&t=${Date.now()}`);
    } finally {
      setRenderingFfmpeg(false);
    }
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
      {/* Left 8 cols: Representative frame + Dual interactive rectangles + Controls */}
      <div className="xl:col-span-8 space-y-4">
        <div className="bg-panel border border-borderSubtle rounded-2xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-white">
                Step 2 — Interactive Crop Canvas (Original Frame {srcDim.w}×{srcDim.h})
              </h2>
              <p className="text-[11px] text-zinc-400">
                Drag and resize FACE CAM (purple) and GAMEPLAY (cyan) boxes
                independently.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1.5 text-xs">
                <span className="text-zinc-400">Frame @</span>
                <input
                  type="number"
                  step="0.5"
                  min={clip.start_sec}
                  max={clip.end_sec}
                  value={Number(sampleTs.toFixed(1))}
                  onChange={(e) => setSampleTs(Number(e.target.value))}
                  className="w-16 px-2 py-1 rounded bg-zinc-900 border border-zinc-700 text-white"
                />
                <button
                  type="button"
                  onClick={() => runDetection(false)}
                  className="px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700 text-white"
                >
                  Load Frame
                </button>
              </div>
              <button
                type="button"
                onClick={() => runDetection(true)}
                disabled={detecting}
                className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-medium text-white inline-flex items-center gap-1.5"
              >
                <Sparkles className="w-3.5 h-3.5" />
                {detecting ? "Detecting..." : "Run AI Detection Again"}
              </button>
            </div>
          </div>

          {/* Interactive frame canvas stage */}
          <div
            ref={stageRef}
            className="relative w-full bg-black rounded-xl overflow-hidden border border-zinc-800 select-none touch-none"
            style={{ aspectRatio: `${srcDim.w} / ${srcDim.h}` }}
          >
            {frameUrl ? (
              <img
                ref={imgRef}
                src={frameUrl}
                crossOrigin="anonymous"
                alt="Representative clip frame"
                onLoad={redrawPreviews}
                className="w-full h-full object-contain pointer-events-none"
              />
            ) : (
              <div className="w-full h-full flex items-center justify-center text-xs text-zinc-500">
                Extracting actual video frame...
              </div>
            )}

            <CropBoxOverlay
              label="GAMEPLAY"
              crop={clip.gameplay_crop_json}
              colorClass="border-cyan-400 bg-cyan-400/10"
              badgeClass="bg-cyan-500 text-black"
              active={activeRole === "gameplay"}
              onStartDrag={(h, e) => startDrag("gameplay", h, e)}
            />
            <CropBoxOverlay
              label="FACE CAM"
              crop={clip.facecam_crop_json}
              colorClass="border-violet-400 bg-violet-500/15"
              badgeClass="bg-violet-600 text-white"
              active={activeRole === "facecam"}
              onStartDrag={(h, e) => startDrag("facecam", h, e)}
            />
          </div>

          {/* Crop editing toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-zinc-800 text-xs">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setActiveRole("facecam")}
                className={`px-3 py-1.5 rounded-lg font-medium ${
                  activeRole === "facecam"
                    ? "bg-violet-600 text-white"
                    : "bg-zinc-900 text-zinc-400"
                }`}
              >
                Editing: Facecam
              </button>
              <button
                type="button"
                onClick={() => setActiveRole("gameplay")}
                className={`px-3 py-1.5 rounded-lg font-medium ${
                  activeRole === "gameplay"
                    ? "bg-cyan-600 text-white"
                    : "bg-zinc-900 text-zinc-400"
                }`}
              >
                Editing: Gameplay
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() =>
                  updateActiveCrop({ zoom: Math.min(4, activeCrop.zoom + 0.15) })
                }
                className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-200 inline-flex items-center gap-1"
              >
                <ZoomIn className="w-3.5 h-3.5" /> Zoom+
              </button>
              <button
                type="button"
                onClick={() =>
                  updateActiveCrop({ zoom: Math.max(1, activeCrop.zoom - 0.15) })
                }
                className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-200 inline-flex items-center gap-1"
              >
                <ZoomOut className="w-3.5 h-3.5" /> Zoom-
              </button>
              <button
                type="button"
                onClick={() =>
                  updateActiveCrop({ x: 0, y: 0, w: 1, h: 1, zoom: 1, pan_x: 0, pan_y: 0 })
                }
                className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-200 inline-flex items-center gap-1"
              >
                <Maximize2 className="w-3.5 h-3.5" /> Fit to Source
              </button>
              <button
                type="button"
                onClick={() => onChange({ facecam_crop_json: DEFAULT_FACECAM })}
                className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-300"
              >
                Reset Facecam
              </button>
              <button
                type="button"
                onClick={() => onChange({ gameplay_crop_json: DEFAULT_GAMEPLAY })}
                className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-300"
              >
                Reset Gameplay
              </button>
              <button
                type="button"
                onClick={() =>
                  onChange({
                    facecam_crop_json: DEFAULT_FACECAM,
                    gameplay_crop_json: DEFAULT_GAMEPLAY,
                  })
                }
                className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-300 inline-flex items-center gap-1"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Reset All
              </button>
            </div>
          </div>

          {/* Numeric crop & pan controls */}
          <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 text-xs pt-1">
            <NumField
              label="X %"
              val={Math.round(activeCrop.x * 100)}
              onChange={(v) => updateActiveCrop({ x: v / 100 })}
            />
            <NumField
              label="Y %"
              val={Math.round(activeCrop.y * 100)}
              onChange={(v) => updateActiveCrop({ y: v / 100 })}
            />
            <NumField
              label="Width %"
              val={Math.round(activeCrop.w * 100)}
              onChange={(v) => updateActiveCrop({ w: v / 100 })}
            />
            <NumField
              label="Height %"
              val={Math.round(activeCrop.h * 100)}
              onChange={(v) => updateActiveCrop({ h: v / 100 })}
            />
            <NumField
              label="Zoom ×"
              step={0.1}
              val={Number(activeCrop.zoom.toFixed(2))}
              onChange={(v) => updateActiveCrop({ zoom: v })}
            />
            <NumField
              label="Pan X"
              step={0.1}
              val={Number(activeCrop.pan_x.toFixed(2))}
              onChange={(v) => updateActiveCrop({ pan_x: v })}
            />
          </div>
        </div>

        {/* Composition & Split Styling Controls */}
        <div className="bg-panel border border-borderSubtle rounded-2xl p-4 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Sliders className="w-4 h-4 text-violet-400" /> Composition &
              Split Controls
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {SPLIT_PRESETS.map((sp) => (
                <button
                  key={sp.label}
                  type="button"
                  onClick={() =>
                    onChange({
                      split_preset: sp.label,
                      split_ratio: sp.ratio,
                    })
                  }
                  className={`px-2.5 py-1 rounded-lg text-xs border ${
                    clip.split_preset === sp.label
                      ? "bg-violet-600 border-violet-500 text-white"
                      : "bg-zinc-900 border-zinc-800 text-zinc-400"
                  }`}
                >
                  {sp.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <label className="text-zinc-400 block mb-1">
                Primary Ratio ({Math.round(clip.split_ratio * 100)}%)
              </label>
              <input
                type="range"
                min={0.2}
                max={0.8}
                step={0.01}
                value={clip.split_ratio}
                onChange={(e) =>
                  onChange({
                    split_preset: "custom",
                    split_ratio: Number(e.target.value),
                  })
                }
                className="w-full accent-violet-500"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">
                Spacing ({clip.composition_json.spacing}px)
              </label>
              <input
                type="range"
                min={0}
                max={60}
                value={clip.composition_json.spacing}
                onChange={(e) =>
                  updateComposition({ spacing: Number(e.target.value) })
                }
                className="w-full accent-violet-500"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">
                Padding ({clip.composition_json.padding}px)
              </label>
              <input
                type="range"
                min={0}
                max={80}
                value={clip.composition_json.padding}
                onChange={(e) =>
                  updateComposition({ padding: Number(e.target.value) })
                }
                className="w-full accent-violet-500"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">
                Border Radius ({clip.composition_json.border_radius}px)
              </label>
              <input
                type="range"
                min={0}
                max={60}
                value={clip.composition_json.border_radius}
                onChange={(e) =>
                  updateComposition({ border_radius: Number(e.target.value) })
                }
                className="w-full accent-violet-500"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">
                Border Thickness ({clip.composition_json.border_thickness}px)
              </label>
              <input
                type="range"
                min={0}
                max={16}
                value={clip.composition_json.border_thickness}
                onChange={(e) =>
                  updateComposition({
                    border_thickness: Number(e.target.value),
                  })
                }
                className="w-full accent-violet-500"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">
                Background Blur ({clip.composition_json.bg_blur})
              </label>
              <input
                type="range"
                min={0}
                max={40}
                value={clip.composition_json.bg_blur}
                onChange={(e) =>
                  updateComposition({ bg_blur: Number(e.target.value) })
                }
                className="w-full accent-violet-500"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">Bg Color</label>
              <input
                type="color"
                value={clip.composition_json.bg_color || "#09090b"}
                onChange={(e) =>
                  updateComposition({ bg_color: e.target.value })
                }
                className="w-full h-8 rounded bg-zinc-900 border border-zinc-800 cursor-pointer"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">Fit Behavior</label>
              <select
                value={clip.composition_json.gameplay_fit || "cover"}
                onChange={(e) =>
                  updateComposition({
                    gameplay_fit: e.target.value as "cover" | "contain",
                    facecam_fit: e.target.value as "cover" | "contain",
                  })
                }
                className="w-full px-2 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-white"
              >
                <option value="cover">Fill Panel (Cover)</option>
                <option value="contain">Fit Whole Crop (Contain)</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      {/* Right 4 cols: 3 Live Synchronized Previews */}
      <div className="xl:col-span-4 space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <div className="bg-panel border border-borderSubtle rounded-2xl p-3 space-y-2">
            <div className="text-[11px] font-semibold text-violet-300">
              1. Facecam Preview
            </div>
            <canvas
              ref={facePreviewRef}
              width={240}
              height={160}
              className="w-full rounded-lg bg-black border border-zinc-800"
            />
          </div>
          <div className="bg-panel border border-borderSubtle rounded-2xl p-3 space-y-2">
            <div className="text-[11px] font-semibold text-cyan-300">
              2. Gameplay Preview
            </div>
            <canvas
              ref={gamePreviewRef}
              width={240}
              height={160}
              className="w-full rounded-lg bg-black border border-zinc-800"
            />
          </div>
        </div>

        <div className="bg-panel border border-borderSubtle rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-xs font-bold text-white">
              3. Live Combined Output ({clip.output_width}×{clip.output_height})
            </div>
            <button
              type="button"
              onClick={verifyWithFfmpeg}
              disabled={renderingFfmpeg}
              className="px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-[11px] text-white inline-flex items-center gap-1"
            >
              <RefreshCw
                className={`w-3 h-3 ${renderingFfmpeg ? "animate-spin" : ""}`}
              />
              Verify FFmpeg
            </button>
          </div>
          <div className="flex justify-center bg-zinc-950 rounded-xl p-3 border border-zinc-800">
            <canvas
              ref={compPreviewRef}
              width={270}
              height={480}
              className="max-h-[420px] w-auto rounded-lg shadow-xl border border-zinc-800"
            />
          </div>
          {ffmpegPreviewUrl && (
            <div className="space-y-1.5 pt-2 border-t border-zinc-800">
              <div className="text-[11px] text-emerald-400">
                Actual FFmpeg Composed Frame:
              </div>
              <img
                src={ffmpegPreviewUrl}
                alt="FFmpeg preview"
                className="max-h-56 mx-auto rounded-lg border border-emerald-500/40"
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function CropBoxOverlay({
  label,
  crop,
  colorClass,
  badgeClass,
  active,
  onStartDrag,
}: {
  label: string;
  crop: CropBox;
  colorClass: string;
  badgeClass: string;
  active: boolean;
  onStartDrag: (h: Handle, e: React.PointerEvent) => void;
}) {
  const handles: { h: Handle; cls: string }[] = [
    { h: "nw", cls: "-top-1.5 -left-1.5 cursor-nwse-resize" },
    { h: "ne", cls: "-top-1.5 -right-1.5 cursor-nesw-resize" },
    { h: "sw", cls: "-bottom-1.5 -left-1.5 cursor-nesw-resize" },
    { h: "se", cls: "-bottom-1.5 -right-1.5 cursor-nwse-resize" },
    { h: "n", cls: "-top-1.5 left-1/2 -translate-x-1/2 cursor-ns-resize" },
    { h: "s", cls: "-bottom-1.5 left-1/2 -translate-x-1/2 cursor-ns-resize" },
    { h: "w", cls: "top-1/2 -left-1.5 -translate-y-1/2 cursor-ew-resize" },
    { h: "e", cls: "top-1/2 -right-1.5 -translate-y-1/2 cursor-ew-resize" },
  ];

  return (
    <div
      onPointerDown={(e) => onStartDrag("move", e)}
      style={{
        left: `${crop.x * 100}%`,
        top: `${crop.y * 100}%`,
        width: `${crop.w * 100}%`,
        height: `${crop.h * 100}%`,
      }}
      className={`absolute border-2 cursor-move ${colorClass} ${
        active ? "ring-2 ring-white/70 z-20" : "z-10"
      }`}
    >
      <span
        className={`absolute -top-5 left-0 px-1.5 py-0.5 rounded text-[10px] font-bold tracking-wide ${badgeClass}`}
      >
        {label}
      </span>
      {handles.map((item) => (
        <div
          key={item.h}
          onPointerDown={(e) => onStartDrag(item.h, e)}
          className={`absolute w-3 h-3 rounded-sm bg-white border border-black ${item.cls}`}
        />
      ))}
    </div>
  );
}

function NumField({
  label,
  val,
  step = 1,
  onChange,
}: {
  label: string;
  val: number;
  step?: number;
  onChange: (v: number) => void;
}) {
  return (
    <div>
      <label className="text-[11px] text-zinc-400 block mb-0.5">{label}</label>
      <input
        type="number"
        step={step}
        value={val}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full px-2 py-1 rounded bg-zinc-900 border border-zinc-800 text-white"
      />
    </div>
  );
}
