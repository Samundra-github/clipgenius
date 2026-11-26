import type { CompositionConfig, CropBox } from "./types";

export interface PanelRect {
  role: "facecam" | "gameplay";
  x: number;
  y: number;
  w: number;
  h: number;
}

function even(n: number): number {
  const v = Math.max(2, Math.round(n));
  return v % 2 === 0 ? v : v - 1;
}

export function resolveOutputDimensions(
  aspectRatio: string,
  width?: number,
  height?: number
): { width: number; height: number } {
  if (aspectRatio === "16:9") return { width: 1920, height: 1080 };
  if (aspectRatio === "1:1") return { width: 1080, height: 1080 };
  if (aspectRatio === "custom" && width && height) {
    return { width: even(Math.max(320, width)), height: even(Math.max(320, height)) };
  }
  return { width: even(width || 1080), height: even(height || 1920) };
}

export function computeEffectiveCrop(
  crop: CropBox,
  srcW: number,
  srcH: number
): { sx: number; sy: number; sw: number; sh: number } {
  const zoom = Math.max(1, Math.min(4, crop.zoom || 1));
  const effW = Math.max(0.04, Math.min(1, crop.w)) / zoom;
  const effH = Math.max(0.04, Math.min(1, crop.h)) / zoom;
  const cx = crop.x + crop.w / 2 + (crop.pan_x || 0) * ((crop.w - effW) / 2);
  const cy = crop.y + crop.h / 2 + (crop.pan_y || 0) * ((crop.h - effH) / 2);
  const nx = Math.max(0, Math.min(1 - effW, cx - effW / 2));
  const ny = Math.max(0, Math.min(1 - effH, cy - effH / 2));

  const sw = Math.min(srcW, Math.max(2, even(effW * srcW)));
  const sh = Math.min(srcH, Math.max(2, even(effH * srcH)));
  const sx = Math.max(0, Math.min(srcW - sw, Math.round(nx * srcW)));
  const sy = Math.max(0, Math.min(srcH - sh, Math.round(ny * srcH)));
  return { sx, sy, sw, sh };
}

export function computeLayoutPanels(
  layout: string,
  outW: number,
  outH: number,
  splitRatio: number,
  composition: CompositionConfig
): PanelRect[] {
  const pad = Math.max(0, composition.padding || 0);
  const gap = Math.max(0, composition.spacing || 0);
  const ratio = Math.max(0.15, Math.min(0.85, splitRatio || 0.4));

  const ix = pad;
  const iy = pad;
  const iw = Math.max(64, outW - 2 * pad);
  const ih = Math.max(64, outH - 2 * pad);

  if (layout === "fullscreen_gameplay") {
    return [{ role: "gameplay", x: ix, y: iy, w: even(iw), h: even(ih) }];
  }
  if (layout === "fullscreen_facecam") {
    return [{ role: "facecam", x: ix, y: iy, w: even(iw), h: even(ih) }];
  }
  if (
    layout === "facecam_top_gameplay_bottom" ||
    layout === "gameplay_top_facecam_bottom"
  ) {
    const availH = Math.max(64, ih - gap);
    const topH = even(availH * ratio);
    const botH = even(availH - topH);
    const topRole =
      layout === "facecam_top_gameplay_bottom" ? "facecam" : "gameplay";
    const botRole = topRole === "facecam" ? "gameplay" : "facecam";
    return [
      { role: topRole, x: ix, y: iy, w: even(iw), h: topH },
      { role: botRole, x: ix, y: iy + topH + gap, w: even(iw), h: botH },
    ];
  }
  if (
    layout === "facecam_left_gameplay_right" ||
    layout === "gameplay_left_facecam_right"
  ) {
    const availW = Math.max(64, iw - gap);
    const leftW = even(availW * ratio);
    const rightW = even(availW - leftW);
    const leftRole =
      layout === "facecam_left_gameplay_right" ? "facecam" : "gameplay";
    const rightRole = leftRole === "facecam" ? "gameplay" : "facecam";
    return [
      { role: leftRole, x: ix, y: iy, w: leftW, h: even(ih) },
      { role: rightRole, x: ix + leftW + gap, y: iy, w: rightW, h: even(ih) },
    ];
  }
  if (layout === "facecam_overlay_gameplay") {
    const ov = composition.overlay_box || { x: 0.62, y: 0.04, w: 0.34, h: 0.22 };
    const ow = even(Math.max(0.15, ov.w) * iw);
    const oh = even(Math.max(0.12, ov.h) * ih);
    const ox = Math.min(outW - ow, ix + even(ov.x * iw));
    const oy = Math.min(outH - oh, iy + even(ov.y * ih));
    return [
      { role: "gameplay", x: ix, y: iy, w: even(iw), h: even(ih) },
      { role: "facecam", x: ox, y: oy, w: ow, h: oh },
    ];
  }

  const fb = composition.custom_boxes?.facecam || { x: 0, y: 0, w: 1, h: 0.38 };
  const gb = composition.custom_boxes?.gameplay || {
    x: 0,
    y: 0.38,
    w: 1,
    h: 0.62,
  };
  return [
    {
      role: "gameplay",
      x: ix + Math.round(gb.x * iw),
      y: iy + Math.round(gb.y * ih),
      w: even(gb.w * iw),
      h: even(gb.h * ih),
    },
    {
      role: "facecam",
      x: ix + Math.round(fb.x * iw),
      y: iy + Math.round(fb.y * ih),
      w: even(fb.w * iw),
      h: even(fb.h * ih),
    },
  ];
}

/**
 * Draws an aspect-preserving cropped region onto a canvas context matching FFmpeg composition_engine.py
 */
export function drawPanelToCanvas(
  ctx: CanvasRenderingContext2D,
  source: HTMLImageElement | HTMLVideoElement,
  srcW: number,
  srcH: number,
  crop: CropBox,
  panel: PanelRect,
  fitMode: "cover" | "contain",
  composition: CompositionConfig
) {
  const { sx, sy, sw, sh } = computeEffectiveCrop(crop, srcW, srcH);
  const bt = Math.max(0, Math.min(20, composition.border_thickness || 0));
  const br = Math.max(0, composition.border_radius || 0);

  ctx.save();
  if (br > 0) {
    const r = Math.min(br, Math.min(panel.w, panel.h) / 3);
    ctx.beginPath();
    ctx.roundRect(panel.x, panel.y, panel.w, panel.h, r);
    ctx.clip();
  } else {
    ctx.beginPath();
    ctx.rect(panel.x, panel.y, panel.w, panel.h);
    ctx.clip();
  }

  if (bt > 0) {
    ctx.fillStyle = composition.border_color || "#7c3aed";
    ctx.fillRect(panel.x, panel.y, panel.w, panel.h);
  }

  const ix = panel.x + bt;
  const iy = panel.y + bt;
  const iw = Math.max(4, panel.w - 2 * bt);
  const ih = Math.max(4, panel.h - 2 * bt);

  const srcAsp = sw / sh;
  const dstAsp = iw / ih;

  if (fitMode === "contain") {
    ctx.fillStyle = composition.bg_color || "#09090b";
    ctx.fillRect(ix, iy, iw, ih);
    let dw = iw;
    let dh = ih;
    if (srcAsp > dstAsp) {
      dh = iw / srcAsp;
    } else {
      dw = ih * srcAsp;
    }
    ctx.drawImage(source, sx, sy, sw, sh, ix + (iw - dw) / 2, iy + (ih - dh) / 2, dw, dh);
  } else {
    // cover: crop source to match destination aspect without stretching
    let csx = sx;
    let csy = sy;
    let csw = sw;
    let csh = sh;
    if (srcAsp > dstAsp) {
      csw = sh * dstAsp;
      csx = sx + (sw - csw) / 2;
    } else {
      csh = sw / dstAsp;
      csy = sy + (sh - csh) / 2;
    }
    ctx.drawImage(source, csx, csy, csw, csh, ix, iy, iw, ih);
  }

  ctx.restore();
}
