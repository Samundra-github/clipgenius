import logging
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import ClipProject, ExportRecord, Project
from app.services.audio_service import build_audio_filtergraph
from app.services.composition_engine import (
    build_composition_filtergraph,
    compute_pixel_crop,
    resolve_output_dimensions,
)
from app.services.media_service import pick_best_encoder, probe_video
from app.services.subtitle_service import build_ass_file

logger = logging.getLogger("clipgenius.render_engine")


def _escape_ffmpeg_filter_path(path: Path) -> str:
    # FFmpeg filtergraph escaping on Windows: D:/foo/bar.ass -> D\:/foo/bar.ass
    s = path.resolve().as_posix()
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    return s


def _build_piecewise_crop_exprs(
    base_crop: Dict[str, Any],
    keyframes: List[Dict[str, Any]],
    target: str,
    src_w: int,
    src_h: int,
) -> Optional[Tuple[str, str, str, str]]:
    kfs = sorted(
        [k for k in (keyframes or []) if k.get("target") == target],
        key=lambda k: float(k.get("time_sec", 0.0)),
    )
    if not kfs:
        return None

    pts: List[Tuple[float, int, int, int, int, str]] = []
    for k in kfs:
        cx, cy, cw, ch = compute_pixel_crop(k["crop"], src_w, src_h)
        pts.append((float(k["time_sec"]), cx, cy, cw, ch, str(k.get("interpolation", "linear"))))

    def _expr_for_dim(idx: int) -> str:
        # idx: 1=cx, 2=cy, 3=cw, 4=ch
        vals = [p[idx] for p in pts]
        if len(set(vals)) == 1:
            return str(vals[0])

        t0, v0 = pts[0][0], pts[0][idx]
        expr = f"if(lt(t,{t0:.3f}),{v0},"
        closes = 1
        for i in range(len(pts) - 1):
            ta, va = pts[i][0], pts[i][idx]
            tb, vb = pts[i + 1][0], pts[i + 1][idx]
            mode = pts[i][5]
            if mode == "hold" or tb <= ta:
                seg_expr = f"{va}"
            else:
                seg_expr = f"({va}+({vb}-{va})*(t-{ta:.3f})/{(tb-ta):.3f})"
            expr += f"if(lt(t,{tb:.3f}),{seg_expr},"
            closes += 1
        expr += f"{pts[-1][idx]}" + (")" * closes)
        return expr

    # Use constant max safe w/h or dynamic expression if w/h vary
    return _expr_for_dim(3), _expr_for_dim(4), _expr_for_dim(1), _expr_for_dim(2)


def resolve_export_preset(
    preset: str,
    aspect_ratio: str,
    base_w: int,
    base_h: int,
    src_fps: float,
    req_width: Optional[int],
    req_height: Optional[int],
    req_fps: Optional[float],
    req_bitrate: Optional[str],
    req_codec: str,
) -> Dict[str, Any]:
    ow, oh = resolve_output_dimensions(aspect_ratio, base_w, base_h)
    fps = src_fps if src_fps and src_fps > 1 else 30.0

    if preset == "standard":
        return {
            "width": ow,
            "height": oh,
            "fps": min(30.0, fps) if fps > 30 else fps,
            "bitrate": req_bitrate or "6M",
            "crf": "20",
            "codec": req_codec or "h264",
        }
    if preset == "high":
        return {
            "width": ow,
            "height": oh,
            "fps": fps if fps >= 50 else min(60.0, fps * 2 if fps >= 29 else fps),
            "bitrate": req_bitrate or "12M",
            "crf": "17",
            "codec": req_codec or "h264",
        }
    if preset == "ultra":
        if aspect_ratio == "9:16":
            uw, uh = 1440, 2560
        elif aspect_ratio == "16:9":
            uw, uh = 2560, 1440
        elif aspect_ratio == "1:1":
            uw, uh = 1440, 1440
        else:
            uw, uh = int(ow * 1.333), int(oh * 1.333)
        uw = uw if uw % 2 == 0 else uw - 1
        uh = uh if uh % 2 == 0 else uh - 1
        return {
            "width": req_width or uw,
            "height": req_height or uh,
            "fps": req_fps or fps,
            "bitrate": req_bitrate or "22M",
            "crf": "15",
            "codec": req_codec or "h264",
        }

    # custom
    cw, ch = resolve_output_dimensions("custom", req_width or ow, req_height or oh)
    return {
        "width": cw,
        "height": ch,
        "fps": req_fps or fps,
        "bitrate": req_bitrate or "10M",
        "crf": "18",
        "codec": req_codec or "h264",
    }


def _run_ffmpeg_render(
    cmd: List[str],
    duration: float,
    progress_cb: Callable[[int, str, str], None],
    is_cancelled: Callable[[], bool],
) -> Tuple[int, str]:
    stderr_lines: List[str] = []
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)

    def _drain():
        if proc.stderr:
            for line in proc.stderr:
                stderr_lines.append(line)

    t_err = threading.Thread(target=_drain, daemon=True)
    t_err.start()

    if proc.stdout:
        for line in proc.stdout:
            if is_cancelled():
                proc.terminate()
                raise RuntimeError("Render cancelled by user")
            if line.startswith("out_time_us="):
                try:
                    us = int(line.split("=", 1)[1].strip())
                    pct = min(96, max(10, 10 + int((us / max(1.0, duration * 1_000_000)) * 86)))
                    progress_cb(pct, "Rendering MP4", f"Encoding video ({pct}%)...")
                except ValueError:
                    pass

    rc = proc.wait()
    t_err.join(timeout=2)
    return rc, "".join(stderr_lines)


def run_render_export_task(
    task_id: str,
    payload: Dict[str, Any],
    progress_cb: Callable[[int, str, str], None],
    is_cancelled: Callable[[], bool],
) -> Dict[str, Any]:
    settings = get_settings()
    export_id = payload["export_id"]
    clip_id = payload["clip_id"]
    use_hw = bool(payload.get("use_hw_accel", settings.PREFER_HW_ACCEL))

    db = SessionLocal()
    try:
        exp = db.get(ExportRecord, export_id)
        clip = db.get(ClipProject, clip_id)
        if not exp or not clip:
            raise RuntimeError("Export record or clip not found")
        proj = db.get(Project, clip.project_id)
        if not proj or not proj.file_path:
            raise RuntimeError("Project source video missing")

        exp.status = "running"
        db.commit()

        video_path = proj.file_path
        src_w, src_h = proj.width, proj.height
        has_audio = bool(proj.audio_codec)
        start_sec = float(clip.start_sec)
        end_sec = float(clip.end_sec)
        duration = max(0.2, end_sec - start_sec)

        out_w, out_h = exp.width, exp.height
        fps = exp.fps
        bitrate = exp.bitrate
        codec = exp.codec

        layout = clip.layout
        split_ratio = clip.split_ratio
        facecam_crop = dict(clip.facecam_crop_json)
        gameplay_crop = dict(clip.gameplay_crop_json)
        composition = dict(clip.composition_json)
        keyframes = list(clip.keyframes_json or [])
        subtitles = dict(clip.subtitles_json or {})
        audio_cfg = dict(clip.audio_json or {})
        out_path = Path(exp.file_path)
    finally:
        db.close()

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        progress_cb(5, "Preparing filtergraph", "Building layout, keyframe crops, subtitles, and audio...")

        crop_overrides: Dict[str, Tuple[str, str, str, str]] = {}
        fc_expr = _build_piecewise_crop_exprs(facecam_crop, keyframes, "facecam", src_w, src_h)
        if fc_expr:
            crop_overrides["facecam"] = fc_expr
        gc_expr = _build_piecewise_crop_exprs(gameplay_crop, keyframes, "gameplay", src_w, src_h)
        if gc_expr:
            crop_overrides["gameplay"] = gc_expr

        v_fg, v_label = build_composition_filtergraph(
            src_w=src_w,
            src_h=src_h,
            layout=layout,
            out_w=out_w,
            out_h=out_h,
            split_ratio=split_ratio,
            facecam_crop=facecam_crop,
            gameplay_crop=gameplay_crop,
            composition=composition,
            is_still_image=False,
            crop_expr_overrides=crop_overrides or None,
        )

        # If keyframes exist and change crop dimensions, evaluate scale per-frame
        if crop_overrides:
            v_fg = v_fg.replace(":flags=lanczos", ":flags=lanczos:eval=frame")

        fg_parts = [v_fg]

        # Optional subtitles burn-in
        has_subs = bool(subtitles.get("enabled", True) and subtitles.get("segments"))
        if has_subs:
            ass_path = settings.temp_dir / f"subs_{export_id}.ass"
            build_ass_file(subtitles, out_w, out_h, ass_path)
            ass_esc = _escape_ffmpeg_filter_path(ass_path)
            fg_parts.append(f"[{v_label}]ass='{ass_esc}'[v_sub]")
            v_label = "v_sub"

        # Optional background music input
        music_path = audio_cfg.get("music_path")
        has_music = bool(music_path and Path(music_path).exists() and float(audio_cfg.get("music_volume", 0.25)) > 0)
        music_idx = 1 if has_music else None

        a_fg, a_label = build_audio_filtergraph(
            has_source_audio=has_audio,
            audio_cfg=audio_cfg,
            clip_duration=duration,
            start_input_idx=0,
            music_input_idx=music_idx,
        )
        if a_fg:
            fg_parts.append(a_fg)

        full_fg = ";".join(fg_parts)

        preferred_enc = pick_best_encoder(codec=codec, use_hw_accel=use_hw)
        fallback_enc = "libx265" if codec in ("h265", "hevc") else "libx264"
        encoders_to_try = [preferred_enc] if preferred_enc == fallback_enc else [preferred_enc, fallback_enc]

        chosen_enc = fallback_enc
        last_err = ""
        for enc in encoders_to_try:
            cmd = [
                settings.FFMPEG_BIN,
                "-y",
                "-ss",
                f"{start_sec:.3f}",
                "-t",
                f"{duration:.3f}",
                "-i",
                str(video_path),
            ]
            if has_music:
                cmd.extend(["-stream_loop", "-1", "-i", str(music_path)])

            cmd.extend([
                "-filter_complex",
                full_fg,
                "-map",
                f"[{v_label}]",
            ])
            if a_label:
                cmd.extend(["-map", f"[{a_label}]"])
            else:
                cmd.append("-an")

            cmd.extend(["-r", f"{fps:.3f}", "-c:v", enc, "-pix_fmt", "yuv420p"])
            if enc in ("libx264", "libx265"):
                cmd.extend(["-preset", "medium", "-b:v", bitrate, "-maxrate", bitrate, "-bufsize", "16M"])
            else:
                cmd.extend(["-b:v", bitrate])

            if a_label:
                cmd.extend(["-c:a", "aac", "-b:a", "192k"])

            cmd.extend(["-movflags", "+faststart", "-progress", "pipe:1", "-nostats", str(out_path)])

            progress_cb(12, "Rendering MP4", f"Encoding with {enc}...")
            rc, stderr = _run_ffmpeg_render(cmd, duration, progress_cb, is_cancelled)
            if rc == 0 and out_path.exists() and out_path.stat().st_size > 1024:
                chosen_enc = enc
                break
            last_err = stderr
            logger.warning("Encoder %s failed (rc=%s), trying fallback if available: %s", enc, rc, stderr[-300:])
        else:
            raise RuntimeError(f"FFmpeg export render failed: {last_err[-600:]}")

        out_meta = probe_video(out_path)
        db2 = SessionLocal()
        try:
            exp2 = db2.get(ExportRecord, export_id)
            if exp2:
                exp2.status = "completed"
                exp2.hw_accel_used = chosen_enc
                exp2.file_size_bytes = out_meta["file_size_bytes"]
                exp2.duration_sec = out_meta["duration_sec"]
                exp2.width = out_meta["width"]
                exp2.height = out_meta["height"]
                exp2.resolution = f"{out_meta['width']}x{out_meta['height']}"
                exp2.error_message = None
                db2.commit()
        finally:
            db2.close()

        return {
            "export_id": export_id,
            "file_path": str(out_path),
            "encoder": chosen_enc,
            **out_meta,
        }
    except Exception as exc:
        edb = SessionLocal()
        try:
            e2 = edb.get(ExportRecord, export_id)
            if e2:
                e2.status = "failed"
                e2.error_message = str(exc)
                edb.commit()
        finally:
            edb.close()
        raise
