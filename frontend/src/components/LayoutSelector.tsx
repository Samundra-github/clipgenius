"use client";

import React from "react";

export const LAYOUT_OPTIONS = [
  {
    id: "facecam_top_gameplay_bottom",
    label: "Facecam Top / Gameplay Bottom",
    desc: "Classic streamer vertical split",
  },
  {
    id: "gameplay_top_facecam_bottom",
    label: "Gameplay Top / Facecam Bottom",
    desc: "Action-first top panel",
  },
  {
    id: "facecam_left_gameplay_right",
    label: "Facecam Left / Gameplay Right",
    desc: "Side-by-side split",
  },
  {
    id: "gameplay_left_facecam_right",
    label: "Gameplay Left / Facecam Right",
    desc: "Mirrored side-by-side",
  },
  {
    id: "fullscreen_gameplay",
    label: "Full-Screen Gameplay",
    desc: "100% gameplay crop",
  },
  {
    id: "fullscreen_facecam",
    label: "Full-Screen Facecam",
    desc: "100% speaker / reaction crop",
  },
  {
    id: "facecam_overlay_gameplay",
    label: "Facecam Overlay on Gameplay",
    desc: "Full gameplay + floating PiP cam",
  },
  {
    id: "custom",
    label: "Custom Layout",
    desc: "Custom panel coordinates",
  },
];

export const ASPECT_OPTIONS = [
  { id: "9:16", label: "9:16 Portrait", w: 1080, h: 1920 },
  { id: "16:9", label: "16:9 Landscape", w: 1920, h: 1080 },
  { id: "1:1", label: "1:1 Square", w: 1080, h: 1080 },
  { id: "custom", label: "Custom", w: 1080, h: 1920 },
];

export default function LayoutSelector({
  layout,
  aspectRatio,
  outputWidth,
  outputHeight,
  onSelectLayout,
  onSelectAspect,
}: {
  layout: string;
  aspectRatio: string;
  outputWidth: number;
  outputHeight: number;
  onSelectLayout: (layout: string) => void;
  onSelectAspect: (ratio: string, w: number, h: number) => void;
}) {
  return (
    <div className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-bold text-white">
            Step 1 — Choose Output Layout & Aspect Ratio
          </h2>
          <p className="text-xs text-zinc-400">
            Select your composition preset before fine-tuning facecam and
            gameplay crop boxes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {ASPECT_OPTIONS.map((a) => (
            <button
              key={a.id}
              type="button"
              onClick={() => onSelectAspect(a.id, a.w, a.h)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                aspectRatio === a.id
                  ? "bg-violet-600/20 border-violet-500 text-white"
                  : "bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-white"
              }`}
            >
              {a.label}
            </button>
          ))}
          {aspectRatio === "custom" && (
            <div className="flex items-center gap-1.5 text-xs">
              <input
                type="number"
                value={outputWidth}
                onChange={(e) =>
                  onSelectAspect("custom", Number(e.target.value), outputHeight)
                }
                className="w-16 px-2 py-1 rounded bg-zinc-900 border border-zinc-700 text-white"
              />
              <span>×</span>
              <input
                type="number"
                value={outputHeight}
                onChange={(e) =>
                  onSelectAspect("custom", outputWidth, Number(e.target.value))
                }
                className="w-16 px-2 py-1 rounded bg-zinc-900 border border-zinc-700 text-white"
              />
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3">
        {LAYOUT_OPTIONS.map((opt) => {
          const active = layout === opt.id;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => onSelectLayout(opt.id)}
              className={`p-2.5 rounded-xl border text-left transition flex flex-col items-center gap-2 ${
                active
                  ? "bg-violet-600/15 border-violet-500 ring-1 ring-violet-500/40"
                  : "bg-zinc-900/60 border-zinc-800 hover:border-zinc-600"
              }`}
            >
              <MiniPreview id={opt.id} />
              <div className="text-[11px] font-semibold text-white text-center leading-tight">
                {opt.label}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function MiniPreview({ id }: { id: string }) {
  const cam = "bg-violet-500/80 border border-violet-300/60 flex items-center justify-center text-[8px] font-bold text-white";
  const game = "bg-blue-500/60 border border-blue-300/50 flex items-center justify-center text-[8px] font-bold text-white";

  return (
    <div className="w-12 h-20 rounded-md bg-zinc-950 border border-zinc-700 overflow-hidden p-0.5 flex flex-col gap-0.5 relative">
      {id === "facecam_top_gameplay_bottom" && (
        <>
          <div className={`${cam} h-[40%]`}>CAM</div>
          <div className={`${game} flex-1`}>GAME</div>
        </>
      )}
      {id === "gameplay_top_facecam_bottom" && (
        <>
          <div className={`${game} h-[60%]`}>GAME</div>
          <div className={`${cam} flex-1`}>CAM</div>
        </>
      )}
      {id === "facecam_left_gameplay_right" && (
        <div className="flex flex-1 gap-0.5">
          <div className={`${cam} w-1/2`}>C</div>
          <div className={`${game} w-1/2`}>G</div>
        </div>
      )}
      {id === "gameplay_left_facecam_right" && (
        <div className="flex flex-1 gap-0.5">
          <div className={`${game} w-1/2`}>G</div>
          <div className={`${cam} w-1/2`}>C</div>
        </div>
      )}
      {id === "fullscreen_gameplay" && (
        <div className={`${game} flex-1`}>GAME</div>
      )}
      {id === "fullscreen_facecam" && (
        <div className={`${cam} flex-1`}>CAM</div>
      )}
      {id === "facecam_overlay_gameplay" && (
        <>
          <div className={`${game} flex-1`}>GAME</div>
          <div className={`${cam} absolute top-1.5 right-1.5 w-5 h-4 rounded-sm`}>C</div>
        </>
      )}
      {id === "custom" && (
        <>
          <div className={`${cam} h-[35%] w-[85%] mx-auto rounded-sm`}>C</div>
          <div className={`${game} flex-1 rounded-sm`}>CUSTOM</div>
        </>
      )}
    </div>
  );
}
