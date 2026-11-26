import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import uuid

import cv2
import numpy as np

from app.database import SessionLocal
from app.models.entities import ClipProject, Project

logger = logging.getLogger("clipgenius.crop_tracker")


def interpolate_crop(
    base_crop: Dict[str, Any],
    keyframes: List[Dict[str, Any]],
    target: str,
    time_sec: float,
) -> Dict[str, Any]:
    kfs = sorted(
        [k for k in (keyframes or []) if k.get("target") == target],
        key=lambda k: float(k.get("time_sec", 0.0)),
    )
    if not kfs:
        return dict(base_crop)

    t = float(time_sec)
    if t <= float(kfs[0]["time_sec"]):
        return dict(kfs[0]["crop"])
    if t >= float(kfs[-1]["time_sec"]):
        return dict(kfs[-1]["crop"])

    for i in range(len(kfs) - 1):
        a = kfs[i]
        b = kfs[i + 1]
        ta = float(a["time_sec"])
        tb = float(b["time_sec"])
        if ta <= t <= tb:
            if a.get("interpolation") == "hold" or tb <= ta:
                return dict(a["crop"])
            alpha = (t - ta) / (tb - ta)
            ca, cb = a["crop"], b["crop"]
            out = {}
            for key in ("x", "y", "w", "h", "zoom", "pan_x", "pan_y"):
                va = float(ca.get(key, base_crop.get(key, 0.0)))
                vb = float(cb.get(key, base_crop.get(key, 0.0)))
                out[key] = round(va + (vb - va) * alpha, 4)
            return out

    return dict(base_crop)


def _crop_patch(frame: np.ndarray, crop: Dict[str, Any]) -> np.ndarray:
    h, w = frame.shape[:2]
    x0 = max(0, min(w - 2, int(float(crop["x"]) * w)))
    y0 = max(0, min(h - 2, int(float(crop["y"]) * h)))
    cw = max(2, min(w - x0, int(float(crop["w"]) * w)))
    ch = max(2, min(h - y0, int(float(crop["h"]) * h)))
    return frame[y0 : y0 + ch, x0 : x0 + cw]


def track_clip_crops(
    video_path: str | Path,
    start_sec: float,
    end_sec: float,
    facecam_crop: Dict[str, Any],
    gameplay_crop: Dict[str, Any],
    progress_cb: Optional[Callable[[int, str, str], None]] = None,
    is_cancelled: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video for tracking: {video_path}")

    frontal = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    duration = max(0.5, end_sec - start_sec)
    step = 0.75 if duration <= 30.0 else 1.5
    timestamps = list(np.arange(0.0, duration, step))
    if timestamps[-1] < duration - 0.3:
        timestamps.append(max(0.0, duration - 0.1))

    warnings: List[Dict[str, Any]] = []
    suggested_keyframes: List[Dict[str, Any]] = []
    scene_changes: List[float] = []

    ref_face_patch = None
    ref_game_hist = None
    prev_full_gray = None

    try:
        total = len(timestamps)
        for idx, rel_t in enumerate(timestamps):
            if is_cancelled and is_cancelled():
                raise RuntimeError("Crop tracking cancelled")
            if progress_cb:
                progress_cb(10 + int((idx / max(1, total)) * 80), "Tracking crops", f"Analyzing {rel_t:.1f}s / {duration:.1f}s")

            abs_t = start_sec + float(rel_t)
            cap.set(cv2.CAP_PROP_POS_MSEC, abs_t * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue

            h_img, w_img = frame.shape[:2]
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Scene cut check
            if prev_full_gray is not None:
                mad = float(np.mean(cv2.absdiff(gray, prev_full_gray))) / 255.0
                if mad > 0.18:
                    scene_changes.append(round(float(rel_t), 2))
            prev_full_gray = gray

            # Track facecam patch
            f_patch = _crop_patch(gray, facecam_crop)
            if ref_face_patch is None:
                ref_face_patch = cv2.resize(f_patch, (64, 64))
                g_patch = _crop_patch(frame, gameplay_crop)
                ref_game_hist = cv2.calcHist([g_patch], [0, 1], None, [16, 16], [0, 256, 0, 256])
                cv2.normalize(ref_game_hist, ref_game_hist)
                continue

            f_small = cv2.resize(f_patch, (64, 64))
            sim = float(cv2.matchTemplate(f_small, ref_face_patch, cv2.TM_CCOEFF_NORMED)[0][0])
            faces_in_crop = frontal.detectMultiScale(f_patch, 1.15, 4, minSize=(16, 16))
            face_conf = max(0.0, min(1.0, sim))
            if float(np.std(ref_face_patch)) > 10.0 and float(np.std(f_small)) < 4.0:
                face_conf = min(face_conf, 0.15)
            if len(faces_in_crop) > 0:
                face_conf = max(face_conf, 0.85)

            if face_conf < 0.45:
                # Search full frame for where the facecam / template moved!
                suggested = dict(facecam_crop)
                all_faces = frontal.detectMultiScale(gray, 1.15, 4, minSize=(max(16, int(w_img * 0.03)), max(16, int(h_img * 0.04))))
                if len(all_faces) > 0:
                    fx, fy, fw, fh = max(all_faces, key=lambda b: b[2] * b[3])
                    nw = max(float(facecam_crop["w"]), (fw / w_img) * 2.2)
                    nh = max(float(facecam_crop["h"]), (fh / h_img) * 2.2)
                    nx = max(0.0, min(1.0 - nw, (fx + fw / 2.0) / w_img - nw / 2.0))
                    ny = max(0.0, min(1.0 - nh, (fy + fh / 2.0) / h_img - nh * 0.45))
                    suggested = {
                        **facecam_crop,
                        "x": round(nx, 4),
                        "y": round(ny, 4),
                        "w": round(min(1.0, nw), 4),
                        "h": round(min(1.0, nh), 4),
                    }
                else:
                    # Template match over entire frame
                    tw = max(16, int(float(facecam_crop["w"]) * w_img * 0.5))
                    th = max(16, int(float(facecam_crop["h"]) * h_img * 0.5))
                    small_full = cv2.resize(gray, (max(32, w_img // 2), max(32, h_img // 2)))
                    tmpl = cv2.resize(ref_face_patch, (min(small_full.shape[1] - 1, tw), min(small_full.shape[0] - 1, th)))
                    if tmpl.shape[0] < small_full.shape[0] and tmpl.shape[1] < small_full.shape[1]:
                        res = cv2.matchTemplate(small_full, tmpl, cv2.TM_CCOEFF_NORMED)
                        _, max_val, _, max_loc = cv2.minMaxLoc(res)
                        if max_val > 0.55:
                            nx = max(0.0, min(1.0 - float(facecam_crop["w"]), max_loc[0] / small_full.shape[1]))
                            ny = max(0.0, min(1.0 - float(facecam_crop["h"]), max_loc[1] / small_full.shape[0]))
                            suggested = {**facecam_crop, "x": round(nx, 4), "y": round(ny, 4)}

                warnings.append({
                    "time_sec": round(float(rel_t), 2),
                    "target": "facecam",
                    "confidence": round(face_conf, 2),
                    "message": f"Facecam content shifted or low confidence ({face_conf:.2f}) at {rel_t:.1f}s.",
                    "suggested_crop": suggested,
                })
                suggested_keyframes.append({
                    "id": uuid.uuid4().hex[:12],
                    "time_sec": round(float(rel_t), 2),
                    "target": "facecam",
                    "crop": suggested,
                    "interpolation": "linear",
                })

            # Gameplay histogram correlation
            g_patch = _crop_patch(frame, gameplay_crop)
            g_hist = cv2.calcHist([g_patch], [0, 1], None, [16, 16], [0, 256, 0, 256])
            cv2.normalize(g_hist, g_hist)
            g_corr = float(cv2.compareHist(ref_game_hist, g_hist, cv2.HISTCMP_CORREL)) if ref_game_hist is not None else 1.0
            if g_corr < 0.25 and round(float(rel_t), 2) not in scene_changes:
                scene_changes.append(round(float(rel_t), 2))
    finally:
        cap.release()

    return {
        "warnings": warnings,
        "suggested_keyframes": suggested_keyframes,
        "scene_changes": sorted(set(scene_changes)),
        "samples_checked": len(timestamps),
    }


def run_track_crops_task(
    task_id: str,
    payload: Dict[str, Any],
    progress_cb: Callable[[int, str, str], None],
    is_cancelled: Callable[[], bool],
) -> Dict[str, Any]:
    clip_id = payload["clip_id"]
    db = SessionLocal()
    try:
        clip = db.get(ClipProject, clip_id)
        if not clip:
            raise RuntimeError("Clip not found")
        proj = db.get(Project, clip.project_id)
        if not proj or not proj.file_path:
            raise RuntimeError("Project source video missing")
        video_path = proj.file_path
        start_sec = clip.start_sec
        end_sec = clip.end_sec
        fc = dict(clip.facecam_crop_json)
        gc = dict(clip.gameplay_crop_json)
    finally:
        db.close()

    res = track_clip_crops(video_path, start_sec, end_sec, fc, gc, progress_cb=progress_cb, is_cancelled=is_cancelled)

    # Save warnings without silently overwriting user crops
    db2 = SessionLocal()
    try:
        clip2 = db2.get(ClipProject, clip_id)
        if clip2:
            clip2.tracking_warnings_json = res["warnings"]
            db2.commit()
    finally:
        db2.close()

    return res
