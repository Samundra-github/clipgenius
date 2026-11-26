from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np


def _clamp_box(x: float, y: float, w: float, h: float) -> Dict[str, Any]:
    w = max(0.08, min(1.0, float(w)))
    h = max(0.08, min(1.0, float(h)))
    x = max(0.0, min(1.0 - w, float(x)))
    y = max(0.0, min(1.0 - h, float(y)))
    return {
        "x": round(x, 4),
        "y": round(y, 4),
        "w": round(w, 4),
        "h": round(h, 4),
        "zoom": 1.0,
        "pan_x": 0.0,
        "pan_y": 0.0,
    }


def _find_enclosing_pip_box(
    frame: np.ndarray,
    face_norm: Tuple[float, float, float, float],
) -> Tuple[Tuple[float, float, float, float], float]:
    """Looks for a sharp rectangular webcam border around the detected face anywhere in the frame."""
    h_img, w_img = frame.shape[:2]
    fx, fy, fw, fh = face_norm
    fcx, fcy = fx + fw / 2.0, fy + fh / 2.0

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 60, 160)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    best_rect = None
    best_area = 1e9
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        nw, nh = w / w_img, h / h_img
        nx, ny = x / w_img, y / h_img
        if not (0.10 <= nw <= 0.48 and 0.12 <= nh <= 0.52):
            continue
        if nx <= fcx <= nx + nw and ny <= fcy <= ny + nh:
            area = nw * nh
            if area >= fw * fh * 1.3 and area < best_area:
                best_area = area
                best_rect = (nx, ny, nw, nh)

    if best_rect is not None:
        return best_rect, 0.90

    # Expand generously around the detected face without assuming any fixed corner
    cam_w = min(0.45, max(0.20, fw * 2.6))
    cam_h = min(0.45, max(0.24, fh * 2.4))
    cam_x = max(0.0, min(1.0 - cam_w, fcx - cam_w / 2.0))
    cam_y = max(0.0, min(1.0 - cam_h, fcy - cam_h * 0.44))
    return (cam_x, cam_y, cam_w, cam_h), 0.72


def detect_facecam_and_gameplay(
    video_path: str | Path,
    start_sec: float,
    end_sec: float,
    sample_ts: float | None = None,
) -> Dict[str, Any]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video for region detection: {video_path}")

    frontal = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    profile = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")

    duration = max(0.2, end_sec - start_sec)
    if sample_ts is not None:
        timestamps = [sample_ts]
    else:
        timestamps = [start_sec + duration * f for f in (0.15, 0.38, 0.55, 0.78)]

    face_candidates: List[Tuple[float, float, float, float, float]] = []
    src_w, src_h = 1920, 1080
    last_frame = None

    try:
        for ts in timestamps:
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, ts) * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            last_frame = frame
            src_h, src_w = frame.shape[:2]
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            faces = list(frontal.detectMultiScale(gray, 1.15, 5, minSize=(int(src_w * 0.03), int(src_h * 0.04))))
            if not faces:
                faces = list(profile.detectMultiScale(gray, 1.15, 4, minSize=(int(src_w * 0.03), int(src_h * 0.04))))

            for (fx, fy, fw, fh) in faces:
                nx, ny, nw, nh = fx / src_w, fy / src_h, fw / src_w, fh / src_h
                # Prefer face sizes typical of streamer webcams or talking heads
                score = 1.0 - abs(nw - 0.10)
                face_candidates.append((nx, ny, nw, nh, score))
    finally:
        cap.release()

    if face_candidates and last_frame is not None:
        # Median/best candidate across sampled frames
        best = max(face_candidates, key=lambda c: c[4])
        pip_box, conf = _find_enclosing_pip_box(last_frame, best[:4])
        facecam = _clamp_box(*pip_box)
        face_detected = True

        # Suggest gameplay region avoiding heavy webcam overlap if webcam is small PiP
        fx, fy, fw, fh = facecam["x"], facecam["y"], facecam["w"], facecam["h"]
        if fw * fh < 0.25:
            # Choose clean 9:16-friendly or wide center gameplay slice
            if fx < 0.35 and fy < 0.35:
                # Top-left webcam -> gameplay shifted slightly right/center
                gameplay = _clamp_box(max(0.12, fx + fw * 0.5), 0.0, 0.72, 1.0)
            elif fx + fw > 0.65 and fy < 0.35:
                # Top-right webcam
                gameplay = _clamp_box(0.14, 0.0, 0.72, 1.0)
            else:
                gameplay = _clamp_box(0.16, 0.0, 0.68, 1.0)
        else:
            gameplay = _clamp_box(0.16, 0.0, 0.68, 1.0)
    else:
        face_detected = False
        conf = 0.25
        facecam = _clamp_box(0.02, 0.04, 0.24, 0.28)
        gameplay = _clamp_box(0.18, 0.0, 0.64, 1.0)

    return {
        "source_width": int(src_w),
        "source_height": int(src_h),
        "face_detected": face_detected,
        "confidence": round(conf, 2),
        "facecam_crop": facecam,
        "gameplay_crop": gameplay,
    }
