import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.config import get_settings

LAYOUTS = {
    "facecam_top_gameplay_bottom",
    "gameplay_top_facecam_bottom",
    "facecam_left_gameplay_right",
    "gameplay_left_facecam_right",
    "fullscreen_gameplay",
    "fullscreen_facecam",
    "facecam_overlay_gameplay",
    "custom",
}


def _even(n: int) -> int:
    v = max(2, int(round(n)))
    return v if v % 2 == 0 else v - 1


def resolve_output_dimensions(
    aspect_ratio: str,
    output_width: Optional[int] = None,
    output_height: Optional[int] = None,
) -> Tuple[int, int]:
    if aspect_ratio == "16:9":
        return 1920, 1080
    if aspect_ratio == "1:1":
        return 1080, 1080
    if aspect_ratio == "custom" and output_width and output_height:
        return _even(max(320, output_width)), _even(max(320, output_height))
    return _even(output_width or 1080), _even(output_height or 1920)


def compute_pixel_crop(crop: Dict[str, Any], src_w: int, src_h: int) -> Tuple[int, int, int, int]:
    x = float(crop.get("x", 0.0))
    y = float(crop.get("y", 0.0))
    w = max(0.04, min(1.0, float(crop.get("w", 1.0))))
    h = max(0.04, min(1.0, float(crop.get("h", 1.0))))
    zoom = max(1.0, min(4.0, float(crop.get("zoom", 1.0))))
    pan_x = max(-1.0, min(1.0, float(crop.get("pan_x", 0.0))))
    pan_y = max(-1.0, min(1.0, float(crop.get("pan_y", 0.0))))

    eff_w = w / zoom
    eff_h = h / zoom
    cx = x + w / 2.0 + pan_x * (w - eff_w) / 2.0
    cy = y + h / 2.0 + pan_y * (h - eff_h) / 2.0

    nx = max(0.0, min(1.0 - eff_w, cx - eff_w / 2.0))
    ny = max(0.0, min(1.0 - eff_h, cy - eff_h / 2.0))

    cw = min(src_w, max(2, _even(eff_w * src_w)))
    ch = min(src_h, max(2, _even(eff_h * src_h)))
    cx_px = max(0, min(src_w - cw, int(round(nx * src_w))))
    cy_px = max(0, min(src_h - ch, int(round(ny * src_h))))
    return cx_px, cy_px, cw, ch


def compute_layout_panels(
    layout: str,
    out_w: int,
    out_h: int,
    split_ratio: float,
    composition: Dict[str, Any],
) -> List[Dict[str, Any]]:
    pad = max(0, int(composition.get("padding", 0)))
    gap = max(0, int(composition.get("spacing", 0)))
    ratio = max(0.15, min(0.85, float(split_ratio)))

    inner_x = pad
    inner_y = pad
    inner_w = max(64, out_w - 2 * pad)
    inner_h = max(64, out_h - 2 * pad)

    if layout == "fullscreen_gameplay":
        return [{"role": "gameplay", "x": inner_x, "y": inner_y, "w": _even(inner_w), "h": _even(inner_h)}]
    if layout == "fullscreen_facecam":
        return [{"role": "facecam", "x": inner_x, "y": inner_y, "w": _even(inner_w), "h": _even(inner_h)}]

    if layout in ("facecam_top_gameplay_bottom", "gameplay_top_facecam_bottom"):
        avail_h = max(64, inner_h - gap)
        top_h = _even(avail_h * ratio)
        bot_h = _even(avail_h - top_h)
        top_role = "facecam" if layout == "facecam_top_gameplay_bottom" else "gameplay"
        bot_role = "gameplay" if top_role == "facecam" else "facecam"
        return [
            {"role": top_role, "x": inner_x, "y": inner_y, "w": _even(inner_w), "h": top_h},
            {"role": bot_role, "x": inner_x, "y": inner_y + top_h + gap, "w": _even(inner_w), "h": bot_h},
        ]

    if layout in ("facecam_left_gameplay_right", "gameplay_left_facecam_right"):
        avail_w = max(64, inner_w - gap)
        left_w = _even(avail_w * ratio)
        right_w = _even(avail_w - left_w)
        left_role = "facecam" if layout == "facecam_left_gameplay_right" else "gameplay"
        right_role = "gameplay" if left_role == "facecam" else "facecam"
        return [
            {"role": left_role, "x": inner_x, "y": inner_y, "w": left_w, "h": _even(inner_h)},
            {"role": right_role, "x": inner_x + left_w + gap, "y": inner_y, "w": right_w, "h": _even(inner_h)},
        ]

    if layout == "facecam_overlay_gameplay":
        ov = composition.get("overlay_box") or {"x": 0.62, "y": 0.04, "w": 0.34, "h": 0.22}
        ox = inner_x + _even(float(ov.get("x", 0.62)) * inner_w)
        oy = inner_y + _even(float(ov.get("y", 0.04)) * inner_h)
        ow = _even(max(0.15, float(ov.get("w", 0.34))) * inner_w)
        oh = _even(max(0.12, float(ov.get("h", 0.22))) * inner_h)
        return [
            {"role": "gameplay", "x": inner_x, "y": inner_y, "w": _even(inner_w), "h": _even(inner_h)},
            {"role": "facecam", "x": min(out_w - ow, ox), "y": min(out_h - oh, oy), "w": ow, "h": oh},
        ]

    # custom layout
    cboxes = composition.get("custom_boxes") or {}
    fb = cboxes.get("facecam") or {"x": 0.0, "y": 0.0, "w": 1.0, "h": 0.38}
    gb = cboxes.get("gameplay") or {"x": 0.0, "y": 0.38, "w": 1.0, "h": 0.62}
    return [
        {
            "role": "gameplay",
            "x": inner_x + int(round(float(gb["x"]) * inner_w)),
            "y": inner_y + int(round(float(gb["y"]) * inner_h)),
            "w": _even(float(gb["w"]) * inner_w),
            "h": _even(float(gb["h"]) * inner_h),
        },
        {
            "role": "facecam",
            "x": inner_x + int(round(float(fb["x"]) * inner_w)),
            "y": inner_y + int(round(float(fb["y"]) * inner_h)),
            "w": _even(float(fb["w"]) * inner_w),
            "h": _even(float(fb["h"]) * inner_h),
        },
    ]


def _fit_panel_filter(
    in_label: str,
    out_label: str,
    pw: int,
    ph: int,
    fit_mode: str,
    bg_color: str,
    border_thickness: int,
    border_color: str,
    border_radius: int,
) -> str:
    hex_bg = bg_color.lstrip("#")
    hex_bd = border_color.lstrip("#")
    bt = max(0, min(20, int(border_thickness)))
    inner_w = max(8, _even(pw - 2 * bt))
    inner_h = max(8, _even(ph - 2 * bt))

    if fit_mode == "contain":
        scale_part = (
            f"scale={inner_w}:{inner_h}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={inner_w}:{inner_h}:(ow-iw)/2:(oh-ih)/2:color=0x{hex_bg}"
        )
    else:
        scale_part = (
            f"scale={inner_w}:{inner_h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={inner_w}:{inner_h}:(iw-{inner_w})/2:(ih-{inner_h})/2"
        )

    parts = [scale_part, "setsar=1"]
    if bt > 0:
        parts.append(f"pad={pw}:{ph}:{bt}:{bt}:color=0x{hex_bd}")

    if border_radius > 0:
        r = min(int(border_radius), min(pw, ph) // 3)
        if r > 2:
            # Rounded rectangle alpha mask
            parts.append("format=yuva420p")
            alpha_expr = (
                f"if(gt(abs(W/2-X),W/2-{r})*gt(abs(H/2-Y),H/2-{r}),"
                f"if(lte(hypot(abs(W/2-X)-(W/2-{r}),abs(H/2-Y)-(H/2-{r})),{r}),255,0),255)"
            )
            parts.append(f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='{alpha_expr}'")

    return f"[{in_label}]{','.join(parts)}[{out_label}]"


def build_composition_filtergraph(
    src_w: int,
    src_h: int,
    layout: str,
    out_w: int,
    out_h: int,
    split_ratio: float,
    facecam_crop: Dict[str, Any],
    gameplay_crop: Dict[str, Any],
    composition: Dict[str, Any],
    is_still_image: bool = False,
    crop_expr_overrides: Optional[Dict[str, Tuple[str, str, str, str]]] = None,
) -> Tuple[str, str]:
    """
    Returns (filter_complex_string, final_video_label).
    Used identically for Milestone 4 preview-frame AND Milestone 7 full video render.
    """
    panels = compute_layout_panels(layout, out_w, out_h, split_ratio, composition)
    bg_color = str(composition.get("bg_color", "#09090b")).lstrip("#")
    bg_blur = max(0, min(60, int(composition.get("bg_blur", 0))))
    border_radius = max(0, int(composition.get("border_radius", 0)))
    border_thickness = max(0, int(composition.get("border_thickness", 0)))
    border_color = str(composition.get("border_color", "#7c3aed"))

    filters: List[str] = []

    # Split [0:v] once for background canvas + each panel so all branches share exact PTS
    n_panels = len(panels)
    split_labels = ["bg_src"] + [f"src_{i}" for i in range(n_panels)]
    filters.append(f"[0:v]split={len(split_labels)}" + "".join(f"[{l}]" for l in split_labels))

    # Background base canvas
    if bg_blur > 0:
        filters.append(
            f"[bg_src]scale={out_w}:{out_h}:force_original_aspect_ratio=increase:flags=bilinear,"
            f"crop={out_w}:{out_h},boxblur={bg_blur}:2,setsar=1[bgbase]"
        )
    else:
        filters.append(
            f"[bg_src]scale={out_w}:{out_h},setsar=1,"
            f"drawbox=x=0:y=0:w=iw:h=ih:color=0x{bg_color}:t=fill[bgbase]"
        )

    panel_labels: List[str] = []
    for idx, panel in enumerate(panels):
        role = panel["role"]
        crop_dict = facecam_crop if role == "facecam" else gameplay_crop
        fit_mode = str(
            composition.get("facecam_fit" if role == "facecam" else "gameplay_fit", "cover")
        )
        if crop_expr_overrides and role in crop_expr_overrides:
            cw_e, ch_e, cx_e, cy_e = crop_expr_overrides[role]
            crop_str = f"crop=w='{cw_e}':h='{ch_e}':x='{cx_e}':y='{cy_e}'"
        else:
            cx_px, cy_px, cw, ch = compute_pixel_crop(crop_dict, src_w, src_h)
            crop_str = f"crop={cw}:{ch}:{cx_px}:{cy_px}"

        cropped_lbl = f"crp_{idx}"
        filters.append(f"[src_{idx}]{crop_str}[{cropped_lbl}]")

        p_lbl = f"pan_{idx}"
        filters.append(
            _fit_panel_filter(
                cropped_lbl,
                p_lbl,
                panel["w"],
                panel["h"],
                fit_mode,
                bg_color,
                border_thickness,
                border_color,
                border_radius,
            )
        )
        panel_labels.append(p_lbl)

    cur_base = "bgbase"
    for idx, panel in enumerate(panels):
        nxt = "v_comp" if idx == len(panels) - 1 else f"ov_{idx}"
        filters.append(
            f"[{cur_base}][{panel_labels[idx]}]overlay=x={panel['x']}:y={panel['y']}[{nxt}]"
        )
        cur_base = nxt

    return ";".join(filters), cur_base


def render_preview_frame(
    video_path: str | Path,
    timestamp_sec: float,
    src_w: int,
    src_h: int,
    layout: str,
    aspect_ratio: str,
    output_width: int,
    output_height: int,
    split_ratio: float,
    facecam_crop: Dict[str, Any],
    gameplay_crop: Dict[str, Any],
    composition: Dict[str, Any],
    out_path: str | Path,
) -> Tuple[Path, int, int]:
    settings = get_settings()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out_w, out_h = resolve_output_dimensions(aspect_ratio, output_width, output_height)

    fg, out_lbl = build_composition_filtergraph(
        src_w=src_w,
        src_h=src_h,
        layout=layout,
        out_w=out_w,
        out_h=out_h,
        split_ratio=split_ratio,
        facecam_crop=facecam_crop,
        gameplay_crop=gameplay_crop,
        composition=composition,
        is_still_image=True,
    )

    cmd = [
        settings.FFMPEG_BIN,
        "-y",
        "-ss",
        f"{max(0.0, timestamp_sec):.3f}",
        "-i",
        str(video_path),
        "-filter_complex",
        fg,
        "-map",
        f"[{out_lbl}]",
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError(f"FFmpeg composition preview failed: {proc.stderr[-500:]}")
    return out, out_w, out_h
