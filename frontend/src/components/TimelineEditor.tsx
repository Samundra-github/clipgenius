"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Pause,
  Play,
  Plus,
  Scissors,
  Trash2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api } from "@/lib/api";
import type { ClipProject, Keyframe } from "@/lib/types";

const DURATION_PRESETS = [15, 30, 45, 60, 90];

export default function TimelineEditor({
  clip,
  projectId,
  projectDuration,
  fps,
  playheadSec,
  playing,
  onTogglePlay,
  onSeek,
  onStepFrame,
  onUpdateClip,
  onSplitAtPlayhead,
  onAddKeyframe,
  onDeleteKeyframe,
}: {
  clip: ClipProject;
  projectId: string;
  projectDuration: number;
  fps: number;
  playheadSec: number; // relative to clip start [0..clipDuration]
  playing: boolean;
  onTogglePlay: () => void;
  onSeek: (relSec: number) => void;
  onStepFrame: (delta: number) => void;
  onUpdateClip: (patch: Partial<ClipProject>) => void;
  onSplitAtPlayhead: () => void;
  onAddKeyframe: (target: "facecam" | "gameplay") => void;
  onDeleteKeyframe: (kfId: string) => void;
}) {
  const [zoom, setZoom] = useState(1.0);
  const [waveform, setWaveform] = useState<number[]>([]);
  const clipDur = Math.max(0.5, clip.end_sec - clip.start_sec);

  useEffect(() => {
    api
      .getWaveform(projectId, clip.start_sec, clip.end_sec, 120)
      .then((w) => setWaveform(w.peaks))
      .catch(() => {});
  }, [projectId, clip.start_sec, clip.end_sec]);

  const setDurationPreset = (secs: number) => {
    const newEnd = Math.min(projectDuration || clip.start_sec + secs, clip.start_sec + secs);
    onUpdateClip({ end_sec: Number(newEnd.toFixed(2)) });
  };

  const handleTrackClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    onSeek(ratio * clipDur);
  };

  const facecamKfs = (clip.keyframes_json || []).filter((k) => k.target === "facecam");
  const gameplayKfs = (clip.keyframes_json || []).filter((k) => k.target === "gameplay");
  const subs = clip.subtitles_json?.segments || [];

  return (
    <div className="bg-panel border border-borderSubtle rounded-2xl p-4 space-y-3">
      {/* Transport & Duration Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-2 border-b border-zinc-800">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onTogglePlay}
            className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-semibold text-white inline-flex items-center gap-1.5"
          >
            {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            {playing ? "Pause" : "Play"}
          </button>
          <button
            type="button"
            onClick={() => onStepFrame(-1)}
            className="px-2 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-xs text-zinc-200 inline-flex items-center"
            title={`Step -1 frame (${fps} fps)`}
          >
            <ChevronLeft className="w-3.5 h-3.5" /> -1f
          </button>
          <button
            type="button"
            onClick={() => onStepFrame(1)}
            className="px-2 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-xs text-zinc-200 inline-flex items-center"
            title={`Step +1 frame (${fps} fps)`}
          >
            +1f <ChevronRight className="w-3.5 h-3.5" />
          </button>
          <span className="text-xs font-mono text-zinc-200 ml-1">
            {playheadSec.toFixed(2)}s / {clipDur.toFixed(2)}s
          </span>
          <button
            type="button"
            onClick={onSplitAtPlayhead}
            className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 hover:border-blue-500 text-xs text-zinc-200 inline-flex items-center gap-1 ml-2"
            title="Create new clip from playhead to end"
          >
            <Scissors className="w-3.5 h-3.5 text-blue-400" /> Split
          </button>
        </div>

        {/* Manual Start/End & Duration Presets */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="flex items-center gap-1">
            <span className="text-zinc-400">In:</span>
            <input
              type="number"
              step="0.5"
              min={0}
              max={Math.max(0, clip.end_sec - 1)}
              value={clip.start_sec}
              onChange={(e) => onUpdateClip({ start_sec: Number(e.target.value) })}
              className="w-16 px-2 py-1 rounded bg-zinc-900 border border-zinc-800 text-white"
            />
            <span className="text-zinc-400 ml-1">Out:</span>
            <input
              type="number"
              step="0.5"
              min={clip.start_sec + 1}
              max={projectDuration || clip.end_sec + 60}
              value={clip.end_sec}
              onChange={(e) => onUpdateClip({ end_sec: Number(e.target.value) })}
              className="w-16 px-2 py-1 rounded bg-zinc-900 border border-zinc-800 text-white"
            />
          </div>

          <div className="flex items-center gap-1">
            {DURATION_PRESETS.map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setDurationPreset(d)}
                className={`px-2 py-1 rounded border text-[11px] ${
                  Math.abs(clipDur - d) < 0.8
                    ? "bg-violet-600/30 border-violet-500 text-white"
                    : "bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-white"
                }`}
              >
                {d}s
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1 ml-1">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(1, Number((z - 0.5).toFixed(1))))}
              className="p-1 rounded bg-zinc-900 border border-zinc-800 text-zinc-300"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="text-[11px] text-zinc-400 w-9 text-center">{zoom}×</span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(4, Number((z + 0.5).toFixed(1))))}
              className="p-1 rounded bg-zinc-900 border border-zinc-800 text-zinc-300"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Multi-Track Timeline */}
      <div className="overflow-x-auto pb-2">
        <div
          className="relative space-y-1.5 select-none"
          style={{ width: `${Math.round(zoom * 100)}%`, minWidth: "100%" }}
        >
          {/* Time Ruler */}
          <div
            onClick={handleTrackClick}
            className="h-6 bg-zinc-950 rounded border border-zinc-800 relative cursor-pointer flex items-center justify-between px-2 text-[10px] font-mono text-zinc-500"
          >
            <span>0.0s ({clip.start_sec.toFixed(1)}s)</span>
            <span>{(clipDur * 0.25).toFixed(1)}s</span>
            <span>{(clipDur * 0.5).toFixed(1)}s</span>
            <span>{(clipDur * 0.75).toFixed(1)}s</span>
            <span>{clipDur.toFixed(1)}s ({clip.end_sec.toFixed(1)}s)</span>
          </div>

          {/* Track 1: Facecam + Keyframes + Warnings */}
          <TrackRow
            label="Facecam"
            color="bg-violet-950/50 border-violet-500/30"
            onClick={handleTrackClick}
            action={
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onAddKeyframe("facecam");
                }}
                className="text-[10px] px-1.5 py-0.5 rounded bg-violet-600 text-white inline-flex items-center gap-0.5"
              >
                <Plus className="w-2.5 h-2.5" /> KF
              </button>
            }
          >
            {facecamKfs.map((kf) => (
              <KfMarker
                key={kf.id}
                kf={kf}
                clipDur={clipDur}
                color="bg-violet-400"
                onSelect={() => onSeek(kf.time_sec)}
                onDelete={() => onDeleteKeyframe(kf.id)}
              />
            ))}
            {(clip.tracking_warnings_json || []).map((w, i) => (
              <button
                key={i}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onSeek(w.time_sec);
                }}
                title={w.message}
                style={{ left: `${(w.time_sec / clipDur) * 100}%` }}
                className="absolute top-1 -translate-x-1/2 text-amber-400 z-20"
              >
                <AlertTriangle className="w-3.5 h-3.5" />
              </button>
            ))}
          </TrackRow>

          {/* Track 2: Gameplay + Keyframes */}
          <TrackRow
            label="Gameplay"
            color="bg-cyan-950/40 border-cyan-500/30"
            onClick={handleTrackClick}
            action={
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onAddKeyframe("gameplay");
                }}
                className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-600 text-white inline-flex items-center gap-0.5"
              >
                <Plus className="w-2.5 h-2.5" /> KF
              </button>
            }
          >
            {gameplayKfs.map((kf) => (
              <KfMarker
                key={kf.id}
                kf={kf}
                clipDur={clipDur}
                color="bg-cyan-400"
                onSelect={() => onSeek(kf.time_sec)}
                onDelete={() => onDeleteKeyframe(kf.id)}
              />
            ))}
          </TrackRow>

          {/* Track 3: Audio Waveform */}
          <TrackRow
            label="Audio"
            color="bg-emerald-950/30 border-emerald-500/30"
            onClick={handleTrackClick}
          >
            <div className="absolute inset-0 flex items-center gap-[1px] px-1 pointer-events-none">
              {waveform.map((pk, idx) => (
                <div
                  key={idx}
                  className="flex-1 bg-emerald-500/60 rounded-full"
                  style={{ height: `${Math.max(12, Math.round(pk * 85))}%` }}
                />
              ))}
            </div>
          </TrackRow>

          {/* Track 4: Subtitles */}
          <TrackRow
            label="Subtitles"
            color="bg-amber-950/30 border-amber-500/30"
            onClick={handleTrackClick}
          >
            {subs.map((seg) => {
              const leftPct = Math.max(0, (seg.start / clipDur) * 100);
              const widthPct = Math.max(2, ((seg.end - seg.start) / clipDur) * 100);
              return (
                <div
                  key={seg.id}
                  style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                  className="absolute top-1 bottom-1 rounded bg-amber-500/30 border border-amber-400/50 px-1 text-[9px] text-amber-100 truncate flex items-center pointer-events-none"
                >
                  {seg.text}
                </div>
              );
            })}
          </TrackRow>

          {/* Global Playhead Needle */}
          <div
            style={{
              left: `${Math.max(0, Math.min(100, (playheadSec / clipDur) * 100))}%`,
            }}
            className="absolute top-0 bottom-0 w-0.5 bg-red-500 pointer-events-none z-30"
          >
            <div className="w-2.5 h-2.5 -ml-1 bg-red-500 rotate-45" />
          </div>
        </div>
      </div>
    </div>
  );
}

function TrackRow({
  label,
  color,
  onClick,
  action,
  children,
}: {
  label: string;
  color: string;
  onClick: (e: React.MouseEvent<HTMLDivElement>) => void;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center gap-2">
      <div className="w-28 shrink-0 flex items-center justify-between text-[11px] text-zinc-300 font-medium">
        <span>{label}</span>
        {action}
      </div>
      <div
        onClick={onClick}
        className={`flex-1 h-9 rounded-lg border relative overflow-hidden cursor-pointer ${color}`}
      >
        {children}
      </div>
    </div>
  );
}

function KfMarker({
  kf,
  clipDur,
  color,
  onSelect,
  onDelete,
}: {
  kf: Keyframe;
  clipDur: number;
  color: string;
  onSelect: () => void;
  onDelete: () => void;
}) {
  return (
    <div
      style={{ left: `${Math.max(0, Math.min(100, (kf.time_sec / clipDur) * 100))}%` }}
      className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 z-20 group flex items-center"
    >
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          onSelect();
        }}
        title={`${kf.target} @ ${kf.time_sec.toFixed(2)}s (${kf.interpolation})`}
        className={`w-3 h-3 rotate-45 border border-black ${color}`}
      />
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          onDelete();
        }}
        className="hidden group-hover:flex ml-1 p-0.5 rounded bg-red-900 text-white"
        title="Delete keyframe"
      >
        <Trash2 className="w-2.5 h-2.5" />
      </button>
    </div>
  );
}
