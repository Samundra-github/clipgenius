import json
import logging
import re
import subprocess
import threading
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import httpx
import numpy as np

from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import Highlight, Project, TranscriptSegment
from app.services.video_engine import extract_frame, get_or_extract_project_wav

logger = logging.getLogger("clipgenius.ai_analysis")

HYPE_TERMS = {
    "no way", "oh my god", "omg", "what", "bro", "clutch", "insane", "crazy",
    "let's go", "lets go", "wait", "actually", "dead", "gg", "holy", "clip that",
    "unbelievable", "how", "impossible", "laugh", "haha", "wtf", "bruh", "nice",
    "easter egg", "gta", "vice city", "yo", "ayo",
}


def _load_wav_float32(wav_path: Path) -> Tuple[np.ndarray, int]:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    return arr, sr


def _compute_audio_energy_series(samples: np.ndarray, sr: int, bin_sec: float = 0.5) -> Tuple[np.ndarray, np.ndarray]:
    if len(samples) == 0 or sr <= 0:
        return np.zeros(1, dtype=np.float32), np.zeros(1, dtype=np.float32)
    step = max(1, int(sr * bin_sec))
    n_bins = max(1, len(samples) // step)
    trimmed = samples[: n_bins * step].reshape(n_bins, step)
    rms = np.sqrt(np.mean(trimmed * trimmed, axis=1)).astype(np.float32)

    # Combine global z-score with local 60s rolling contrast so multi-hour streams detect local hype peaks
    mean = float(np.mean(rms))
    std = float(np.std(rms)) + 1e-6
    z_global = (rms - mean) / std

    win = min(len(rms), 120)  # 60s @ 0.5s/bin
    if win >= 6:
        kernel = np.ones(win, dtype=np.float32) / float(win)
        local_mean = np.convolve(rms, kernel, mode="same")
        z_local = (rms - local_mean) / std
        z = np.maximum(z_global, z_local * 1.15)
    else:
        z = z_global
    return rms, z


def _load_youtube_captions(video_path: str | Path) -> List[Dict[str, Any]]:
    """Parses yt-dlp .json3 or .vtt captions alongside source video if present."""
    parent = Path(video_path).parent
    segs: List[Dict[str, Any]] = []

    for jp in sorted(parent.glob("*.json3")):
        try:
            data = json.loads(jp.read_text(encoding="utf-8", errors="ignore"))
            for ev in data.get("events", []):
                t_ms = ev.get("tStartMs")
                d_ms = ev.get("dDurationMs", 2000)
                if t_ms is None:
                    continue
                txt = "".join(s.get("utf8", "") for s in (ev.get("segs") or [])).strip()
                txt = re.sub(r"\s+", " ", txt)
                if txt:
                    s_sec = float(t_ms) / 1000.0
                    e_sec = s_sec + max(0.3, float(d_ms) / 1000.0)
                    segs.append({"start_sec": s_sec, "end_sec": e_sec, "text": txt})
            if segs:
                return segs
        except Exception:
            continue

    def _vtt_time(ts: str) -> float:
        parts = ts.strip().replace(",", ".").split(":")
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return 0.0

    for vp in sorted(parent.glob("*.vtt")):
        try:
            lines = vp.read_text(encoding="utf-8", errors="ignore").splitlines()
            cur_s, cur_e = None, None
            buf: List[str] = []
            for ln in lines:
                m = re.match(r"(\d+:[\d:.]+)\s+-->\s+(\d+:[\d:.]+)", ln)
                if m:
                    if cur_s is not None and buf:
                        txt = re.sub(r"<[^>]+>", "", " ".join(buf)).strip()
                        if txt:
                            segs.append({"start_sec": cur_s, "end_sec": cur_e or (cur_s + 2.0), "text": txt})
                    cur_s, cur_e = _vtt_time(m.group(1)), _vtt_time(m.group(2))
                    buf = []
                elif ln.strip() == "":
                    if cur_s is not None and buf:
                        txt = re.sub(r"<[^>]+>", "", " ".join(buf)).strip()
                        if txt:
                            segs.append({"start_sec": cur_s, "end_sec": cur_e or (cur_s + 2.0), "text": txt})
                    cur_s, cur_e, buf = None, None, []
                elif cur_s is not None:
                    buf.append(ln.strip())
            if segs:
                return segs
        except Exception:
            continue
    return segs


def _transcribe_audio_slices(
    samples: np.ndarray,
    sr: int,
    windows: List[Tuple[float, float]],
    model_name: str,
    device: str,
    pct_start: int,
    pct_end: int,
    progress_cb: Callable[[int, str, str], None],
    is_cancelled: Callable[[], bool],
) -> List[Dict[str, Any]]:
    import whisper

    progress_cb(pct_start, "Loading Whisper model", f"Loading '{model_name}' on {device}...")
    model = whisper.load_model(model_name, device=device)

    segments_out: List[Dict[str, Any]] = []
    n_win = max(1, len(windows))

    for idx, (w_start, w_end) in enumerate(windows):
        if is_cancelled():
            raise RuntimeError("AI analysis cancelled by user")
        s_idx = max(0, int(w_start * sr))
        e_idx = min(len(samples), int(w_end * sr))
        chunk_audio = samples[s_idx:e_idx]
        if len(chunk_audio) < sr * 0.2:
            continue
        offset_sec = s_idx / float(sr)
        pct = pct_start + 2 + int((idx / n_win) * max(1, (pct_end - pct_start - 2)))
        progress_cb(pct, "Transcribing speech", f"Whisper segment {idx + 1}/{n_win} ({int(offset_sec)}s+)...")

        res = model.transcribe(
            chunk_audio,
            word_timestamps=True,
            fp16=False,
            verbose=False,
        )
        for seg in res.get("segments", []):
            text = (seg.get("text") or "").strip()
            if not text:
                continue
            s_sec = round(float(seg.get("start", 0.0)) + offset_sec, 3)
            e_sec = round(float(seg.get("end", 0.0)) + offset_sec, 3)
            words = []
            for w in seg.get("words", []) or []:
                wt = (w.get("word") or "").strip()
                if not wt:
                    continue
                words.append({
                    "word": wt,
                    "start": round(float(w.get("start", 0.0)) + offset_sec, 3),
                    "end": round(float(w.get("end", 0.0)) + offset_sec, 3),
                    "probability": round(float(w.get("probability", 1.0)), 3),
                })
            dur = max(0.25, e_sec - s_sec)
            speech_rate = round(len(words or text.split()) / dur, 2)
            segments_out.append({
                "start_sec": s_sec,
                "end_sec": max(s_sec + 0.1, e_sec),
                "text": text,
                "words_json": words,
                "speech_rate": speech_rate,
            })

    return segments_out


def _analyze_visuals_fast(
    video_path: str | Path,
    duration_sec: float,
    pct_start: int,
    pct_end: int,
    progress_cb: Callable[[int, str, str], None],
    is_cancelled: Callable[[], bool],
) -> Tuple[List[float], np.ndarray, np.ndarray]:
    """
    Fast visual motion & scene-cut scanner.
    Uses PySceneDetect only on short videos (<= 5 min). For long streams (> 5 min),
    uses single-pass FFmpeg keyframe-only decoding (-skip_frame nokey) at 160x90 grayscale
    so even 6-12 hour livestreams complete in ~15-35 seconds instead of 12+ hours.
    """
    settings = get_settings()
    n_secs = max(1, int(np.ceil(duration_sec)))
    motion_scores = np.zeros(n_secs, dtype=np.float32)
    face_scores = np.zeros(n_secs, dtype=np.float32)
    scene_cuts: List[float] = []

    if duration_sec <= 300.0:
        progress_cb(pct_start, "Detecting scene changes", "Scanning short video cuts...")
        try:
            from scenedetect import ContentDetector, SceneManager, open_video

            video = open_video(str(video_path))
            sm = SceneManager()
            sm.add_detector(ContentDetector(threshold=28.0))
            sm.detect_scenes(video, frame_skip=1)
            for s_time, _e_time in sm.get_scene_list():
                t = float(s_time.seconds)
                if t > 0.5:
                    scene_cuts.append(round(t, 2))
        except Exception as exc:
            logger.warning("PySceneDetect fallback: %s", exc)

    # Single-pass FFmpeg keyframe rawvideo scan
    sample_fps = 1.0 if duration_sec <= 300.0 else (0.5 if duration_sec <= 3600.0 else 0.25)
    w_s, h_s = 160, 90
    frame_bytes = w_s * h_s
    est_frames = max(1, int(duration_sec * sample_fps))

    progress_cb(pct_start + 2, "Scanning visual motion", f"Fast FFmpeg keyframe scan ({sample_fps} fps)...")

    cmd = [
        settings.FFMPEG_BIN,
        "-v",
        "error",
    ]
    if duration_sec > 300.0:
        cmd.extend(["-skip_frame", "nokey"])
    cmd.extend([
        "-i",
        str(video_path),
        "-vf",
        f"fps={sample_fps},scale={w_s}:{h_s},format=gray",
        "-f",
        "rawvideo",
        "pipe:1",
    ])

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stderr_buf: List[bytes] = []

    def _drain():
        if proc.stderr:
            stderr_buf.append(proc.stderr.read())

    t_err = threading.Thread(target=_drain, daemon=True)
    t_err.start()

    prev_frame: Optional[np.ndarray] = None
    idx = 0
    last_pct = pct_start + 2
    stride_secs = max(1, int(round(1.0 / sample_fps)))

    try:
        while proc.stdout:
            if is_cancelled():
                proc.terminate()
                raise RuntimeError("AI analysis cancelled by user")
            raw = proc.stdout.read(frame_bytes)
            if not raw or len(raw) < frame_bytes:
                break
            cur = np.frombuffer(raw, dtype=np.uint8).astype(np.int16)
            t_sec = idx / sample_fps
            sec_idx = min(n_secs - 1, int(t_sec))

            if prev_frame is not None:
                diff = float(np.mean(np.abs(cur - prev_frame))) / 255.0
                s_end = min(n_secs, sec_idx + stride_secs)
                motion_scores[sec_idx:s_end] = diff
                if duration_sec > 300.0 and diff > 0.16:
                    scene_cuts.append(round(t_sec, 2))
            prev_frame = cur
            idx += 1

            pct = pct_start + 2 + int(min(1.0, idx / est_frames) * max(1, pct_end - pct_start - 2))
            if pct >= last_pct + 4:
                last_pct = pct
                progress_cb(pct, "Scanning visual motion", f"Analyzed {int(t_sec)}s / {int(duration_sec)}s")
    finally:
        proc.wait()
        t_err.join(timeout=2)

    return scene_cuts, motion_scores, face_scores


def _sample_candidate_face_activity(
    video_path: str | Path,
    windows: List[Tuple[float, float]],
) -> Dict[int, float]:
    """Quickly checks Haar face activity at 3 points inside each candidate window."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return {}
    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    out: Dict[int, float] = {}
    try:
        for i, (ws, we) in enumerate(windows):
            centers: List[Tuple[float, float]] = []
            for frac in (0.2, 0.5, 0.8):
                t = ws + (we - ws) * frac
                cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                small = cv2.resize(frame, (320, 180))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, 1.2, 4, minSize=(18, 18))
                if len(faces) > 0:
                    fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
                    centers.append((fx + fw / 2.0, fy + fh / 2.0))
            if len(centers) >= 2:
                moves = [np.hypot(centers[j][0] - centers[j - 1][0], centers[j][1] - centers[j - 1][1]) for j in range(1, len(centers))]
                out[i] = min(1.0, 0.4 + float(max(moves)) / 25.0)
            elif len(centers) == 1:
                out[i] = 0.4
            else:
                out[i] = 0.0
    finally:
        cap.release()
    return out


def _llm_contextual_score(
    provider: str,
    before_text: str,
    clip_text: str,
    after_text: str,
    signals: Dict[str, float],
) -> Optional[Dict[str, Any]]:
    settings = get_settings()
    chosen = provider
    if chosen == "auto":
        if settings.OPENAI_API_KEY:
            chosen = "openai"
        elif settings.GEMINI_API_KEY:
            chosen = "gemini"
        elif settings.ANTHROPIC_API_KEY:
            chosen = "anthropic"
        elif settings.OLLAMA_HOST:
            chosen = "ollama"
        else:
            return None

    prompt = (
        "Evaluate this video highlight candidate for short-form virality. Return ONLY valid JSON with keys: "
        "title (string, <=65 chars), description (string), reason (string), "
        "hook_strength (0-100), entertainment_value (0-100), emotional_intensity (0-100), "
        "visual_engagement (0-100), audio_engagement (0-100), storytelling (0-100), standalone_context (0-100).\n"
        f"Context BEFORE: {before_text[:300]}\n"
        f"CLIP Transcript: {clip_text[:900]}\n"
        f"Context AFTER: {after_text[:300]}\n"
        f"Signals: {json.dumps(signals)}"
    )

    try:
        if chosen == "openai" and settings.OPENAI_API_KEY:
            r = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                json={
                    "model": settings.OPENAI_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                },
                timeout=20.0,
            )
            r.raise_for_status()
            return json.loads(r.json()["choices"][0]["message"]["content"])
        if chosen == "gemini" and settings.GEMINI_API_KEY:
            r = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}",
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
                timeout=20.0,
            )
            r.raise_for_status()
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(txt)
        if chosen == "anthropic" and settings.ANTHROPIC_API_KEY:
            r = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                },
                json={
                    "model": settings.ANTHROPIC_MODEL,
                    "max_tokens": 500,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=20.0,
            )
            r.raise_for_status()
            txt = r.json()["content"][0]["text"]
            m = re.search(r"\{.*\}", txt, re.S)
            return json.loads(m.group(0)) if m else None
        if chosen == "ollama" and settings.OLLAMA_HOST:
            r = httpx.post(
                f"{settings.OLLAMA_HOST.rstrip('/')}/api/generate",
                json={"model": settings.OLLAMA_MODEL, "prompt": prompt, "format": "json", "stream": False},
                timeout=25.0,
            )
            r.raise_for_status()
            return json.loads(r.json()["response"])
    except Exception as exc:
        logger.warning("LLM provider '%s' failed, using local contextual scorer: %s", chosen, exc)
    return None


def _score_candidate_local(
    before_text: str,
    clip_text: str,
    after_text: str,
    peak_z: float,
    mean_motion: float,
    face_act: float,
    cut_count: int,
    speech_rate: float,
    hype_hits: int,
    duration_sec: float,
) -> Tuple[float, Dict[str, float], str, str, str]:
    hook = min(98.0, 48.0 + hype_hits * 8.0 + min(22.0, peak_z * 7.0) + (8.0 if before_text else 0.0))
    audio_eng = min(98.0, 42.0 + max(0.0, peak_z) * 14.0 + min(15.0, speech_rate * 3.5))
    visual_eng = min(98.0, 40.0 + mean_motion * 260.0 + face_act * 28.0 + min(16.0, cut_count * 4.0))
    emotional = min(98.0, 44.0 + hype_hits * 9.0 + max(0.0, peak_z) * 12.0 + face_act * 18.0)
    storytelling = min(96.0, 50.0 + (18.0 if len(clip_text.split()) >= 18 else 6.0) + (12.0 if before_text and after_text else 4.0))
    standalone = min(96.0, 52.0 + (16.0 if 20.0 <= duration_sec <= 65.0 else 6.0) + (10.0 if clip_text.endswith((".", "!", "?")) else 3.0))
    entertainment = round((hook * 0.25 + audio_eng * 0.25 + visual_eng * 0.25 + emotional * 0.25), 1)

    overall = round(
        hook * 0.18
        + entertainment * 0.18
        + emotional * 0.16
        + visual_eng * 0.14
        + audio_eng * 0.14
        + storytelling * 0.10
        + standalone * 0.10,
        1,
    )
    breakdown = {
        "hook_strength": round(hook, 1),
        "entertainment_value": round(entertainment, 1),
        "emotional_intensity": round(emotional, 1),
        "visual_engagement": round(visual_eng, 1),
        "audio_engagement": round(audio_eng, 1),
        "storytelling": round(storytelling, 1),
        "standalone_context": round(standalone, 1),
    }

    words = [w.strip(".,!?\"'") for w in clip_text.split() if len(w.strip(".,!?\"'")) > 2]
    snippet_title = " ".join(words[:7]).strip()
    title = f"{snippet_title[:52]}..." if len(snippet_title) > 52 else (snippet_title or "High-Intensity Moment")
    title = title[0].upper() + title[1:] if title else "Viral Highlight"

    reasons = []
    if peak_z >= 1.2:
        reasons.append(f"strong audio reaction spike (z={peak_z:.1f})")
    if hype_hits > 0:
        reasons.append(f"{hype_hits} high-energy speech cue(s)")
    if mean_motion >= 0.04 or cut_count >= 2:
        reasons.append(f"high visual activity ({cut_count} scene transitions)")
    if face_act >= 0.35:
        reasons.append("active streamer facecam reaction")
    if before_text:
        reasons.append("includes pre-reaction setup for standalone context")
    if not reasons:
        reasons.append("balanced conversational pacing and visual engagement")

    reason_str = "Selected due to " + ", ".join(reasons) + "."
    desc = f"Clip captures {round(duration_sec)}s of action: \"{(clip_text[:110] + '...') if len(clip_text) > 110 else clip_text}\""
    return overall, breakdown, title, desc, reason_str


def run_analyze_project_task(
    task_id: str,
    payload: Dict[str, Any],
    progress_cb: Callable[[int, str, str], None],
    is_cancelled: Callable[[], bool],
) -> Dict[str, Any]:
    settings = get_settings()
    project_id = payload["project_id"]
    target_duration = float(payload.get("target_duration", 45.0))
    max_highlights = int(payload.get("max_highlights", 8))
    whisper_model = str(payload.get("whisper_model") or settings.WHISPER_MODEL or "tiny")
    full_transcribe = bool(payload.get("full_transcribe", False))

    db = SessionLocal()
    try:
        proj = db.get(Project, project_id)
        if not proj or not proj.file_path:
            raise RuntimeError("Project or source video missing")
        video_path = proj.file_path
        duration_sec = float(proj.duration_sec or 0.0)
        has_audio = bool(proj.audio_codec)
        proj.status = "analyzing"
        db.commit()
    finally:
        db.close()

    try:
        segments: List[Dict[str, Any]] = []
        samples = np.zeros(1, dtype=np.float32)
        sr = 16000
        rms = np.zeros(max(1, int(duration_sec * 2)), dtype=np.float32)
        z_scores = np.zeros_like(rms)

        if has_audio:
            progress_cb(5, "Extracting audio", "Extracting 16 kHz mono audio track...")
            wav_path = get_or_extract_project_wav(project_id, video_path)
            progress_cb(12, "Analyzing audio energy", "Computing full-stream loudness and reaction spikes...")
            samples, sr = _load_wav_float32(wav_path)
            rms, z_scores = _compute_audio_energy_series(samples, sr, bin_sec=0.5)

        fast_two_stage = (duration_sec > 2100.0) and (not full_transcribe)

        if fast_two_stage:
            # Stage 1: Full-stream fast FFmpeg keyframe visual scan + optional YT captions
            scene_cuts, motion_scores, face_scores = _analyze_visuals_fast(
                video_path, duration_sec, 18, 45, progress_cb, is_cancelled
            )
            yt_caps = _load_youtube_captions(video_path)
        else:
            # Standard full-video transcription (<= 35 min or explicitly requested)
            if has_audio:
                chunk_sec = 300.0
                wins = [
                    (t0, min(duration_sec, t0 + chunk_sec))
                    for t0 in np.arange(0.0, duration_sec, chunk_sec)
                ]
                segments = _transcribe_audio_slices(
                    samples, sr, wins, whisper_model, settings.WHISPER_DEVICE, 15, 55, progress_cb, is_cancelled
                )
            scene_cuts, motion_scores, face_scores = _analyze_visuals_fast(
                video_path, duration_sec, 56, 78, progress_cb, is_cancelled
            )
            yt_caps = []

        # Build 1-second composite excitement signal across entire recording
        n_secs = max(1, int(np.ceil(duration_sec)))
        timeline = np.zeros(n_secs, dtype=np.float32)
        for s in range(n_secs):
            b0 = min(len(z_scores) - 1, s * 2)
            b1 = min(len(z_scores), s * 2 + 2)
            az = float(np.max(z_scores[b0:b1])) if len(z_scores) else 0.0
            vis = float(motion_scores[s]) * 10.0 + float(face_scores[s]) * 1.5
            timeline[s] = max(0.0, az) * 1.3 + vis

        for seg in (segments or yt_caps):
            lower = seg["text"].lower()
            hits = sum(1 for term in HYPE_TERMS if term in lower)
            sr_rate = float(seg.get("speech_rate", 0.0))
            boost = hits * 1.2 + (0.6 if sr_rate >= 3.2 else 0.0)
            if boost > 0:
                s0 = max(0, int(seg["start_sec"]))
                s1 = min(n_secs, int(np.ceil(seg["end_sec"])))
                timeline[s0:s1] += boost

        kernel = np.ones(min(5, len(timeline)), dtype=np.float32) / float(min(5, len(timeline)))
        smooth = np.convolve(timeline, kernel, mode="same")
        ranked_secs = np.argsort(-smooth)

        min_gap = max(12.0, target_duration * 0.75)
        if duration_sec > 3600.0:
            min_gap = max(min_gap, duration_sec / max(8.0, max_highlights * 3.0))

        pool_target = max(max_highlights * 2, 12) if fast_two_stage else max_highlights
        chosen_peaks: List[int] = []
        for sec in ranked_secs:
            if len(chosen_peaks) >= pool_target:
                break
            if any(abs(int(sec) - p) < min_gap for p in chosen_peaks):
                continue
            chosen_peaks.append(int(sec))

        if not chosen_peaks:
            chosen_peaks = [int(duration_sec * 0.25)]
        chosen_peaks.sort()

        # Candidate windows for Stage 2 targeted Whisper + face activity
        cand_windows: List[Tuple[float, float]] = []
        for peak in chosen_peaks:
            ws = max(0.0, peak - target_duration * 0.55 - 8.0)
            we = min(duration_sec, peak + target_duration * 0.65 + 8.0)
            cand_windows.append((ws, we))

        if fast_two_stage and has_audio:
            segments = _transcribe_audio_slices(
                samples, sr, cand_windows, whisper_model, settings.WHISPER_DEVICE, 48, 80, progress_cb, is_cancelled
            )

        # Attach audio energy to transcript segments
        for seg in segments:
            b0 = max(0, min(len(rms) - 1, int(seg["start_sec"] * 2)))
            b1 = max(b0 + 1, min(len(rms), int(seg["end_sec"] * 2)))
            seg["audio_energy"] = round(float(np.mean(rms[b0:b1])), 4) if len(rms) else 0.0

        progress_cb(82, "Face & context scoring", f"Checking streamer reactions across {len(chosen_peaks)} candidates...")
        face_map = _sample_candidate_face_activity(video_path, cand_windows)

        provider_used = "local-multimodal"
        thumb_dir = settings.frames_dir / project_id / "highlights"
        thumb_dir.mkdir(parents=True, exist_ok=True)

        candidates_scored: List[Tuple[float, Dict[str, Any]]] = []
        for idx, peak in enumerate(chosen_peaks):
            raw_start = max(0.0, peak - target_duration * 0.42)
            raw_end = min(duration_sec, raw_start + target_duration)
            if raw_end - raw_start < min(15.0, duration_sec):
                raw_start = max(0.0, raw_end - min(target_duration, duration_sec))

            if segments:
                start_candidates = [s["start_sec"] for s in segments if raw_start - 6.0 <= s["start_sec"] <= raw_start + 5.0]
                if start_candidates:
                    raw_start = min(start_candidates, key=lambda x: abs(x - raw_start))
                end_candidates = [s["end_sec"] for s in segments if raw_end - 6.0 <= s["end_sec"] <= raw_end + 6.0]
                if end_candidates:
                    raw_end = min(end_candidates, key=lambda x: abs(x - raw_end))

            start_sec = round(max(0.0, raw_start), 2)
            end_sec = round(min(duration_sec, max(start_sec + min(8.0, duration_sec), raw_end)), 2)
            dur = round(end_sec - start_sec, 2)

            before_segs = [s["text"] for s in segments if start_sec - 12.0 <= s["end_sec"] <= start_sec + 0.5]
            clip_segs = [s for s in segments if s["end_sec"] >= start_sec and s["start_sec"] <= end_sec]
            after_segs = [s["text"] for s in segments if end_sec - 0.5 <= s["start_sec"] <= end_sec + 12.0]

            before_text = " ".join(before_segs).strip()
            clip_text = " ".join(s["text"] for s in clip_segs).strip()
            after_text = " ".join(after_segs).strip()

            b0 = max(0, min(len(z_scores) - 1, int(start_sec * 2)))
            b1 = max(b0 + 1, min(len(z_scores), int(end_sec * 2)))
            peak_z = float(np.max(z_scores[b0:b1])) if len(z_scores) else 0.0
            s0, s1 = max(0, int(start_sec)), min(n_secs, max(1, int(np.ceil(end_sec))))
            mean_motion = float(np.mean(motion_scores[s0:s1])) if len(motion_scores) else 0.0
            face_act = float(face_map.get(idx, 0.0))
            cut_count = sum(1 for c in scene_cuts if start_sec <= c <= end_sec)
            avg_sr = float(np.mean([s["speech_rate"] for s in clip_segs])) if clip_segs else 0.0
            hype_hits = sum(1 for term in HYPE_TERMS if term in clip_text.lower())

            llm_res = _llm_contextual_score(
                settings.AI_LLM_PROVIDER,
                before_text,
                clip_text,
                after_text,
                {"peak_audio_z": round(peak_z, 2), "motion": round(mean_motion, 3), "scene_cuts": cut_count},
            )

            if llm_res and all(k in llm_res for k in ("title", "hook_strength", "entertainment_value")):
                provider_used = settings.AI_LLM_PROVIDER if settings.AI_LLM_PROVIDER != "auto" else "external-llm"
                breakdown = {
                    k: float(llm_res.get(k, 70))
                    for k in (
                        "hook_strength", "entertainment_value", "emotional_intensity",
                        "visual_engagement", "audio_engagement", "storytelling", "standalone_context",
                    )
                }
                ai_score = round(sum(breakdown.values()) / 7.0, 1)
                title = str(llm_res["title"])[:200]
                desc = str(llm_res.get("description", ""))
                reason = str(llm_res.get("reason", ""))
            else:
                ai_score, breakdown, title, desc, reason = _score_candidate_local(
                    before_text, clip_text, after_text, peak_z, mean_motion, face_act, cut_count, avg_sr, hype_hits, dur
                )

            if not clip_text:
                clip_text = "(No speech detected in this window — selected from audio/visual activity)"

            candidates_scored.append((
                ai_score,
                {
                    "peak": peak,
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                    "duration_sec": dur,
                    "ai_score": ai_score,
                    "score_breakdown_json": breakdown,
                    "title": title,
                    "description": desc,
                    "transcript_preview": clip_text[:500],
                    "reason": reason,
                },
            ))

        # Keep top max_highlights sorted by AI score
        candidates_scored.sort(key=lambda x: x[0], reverse=True)
        top_items = [item for _, item in candidates_scored[:max_highlights]]

        progress_cb(90, "Extracting thumbnails", f"Generating thumbnails for {len(top_items)} top highlights...")
        highlight_rows: List[Highlight] = []
        for idx, item in enumerate(top_items):
            peak = item.pop("peak")
            thumb_path = thumb_dir / f"hl_{idx:02d}_{int(peak)}.jpg"
            try:
                extract_frame(video_path, min(duration_sec - 0.1, float(peak)), thumb_path, max_width=480)
                t_path_str = str(thumb_path)
            except Exception:
                t_path_str = None
            highlight_rows.append(
                Highlight(
                    project_id=project_id,
                    thumbnail_path=t_path_str,
                    source="ai",
                    selected=False,
                    **item,
                )
            )

        progress_cb(95, "Saving results", "Persisting transcript and AI highlights to database...")
        db2 = SessionLocal()
        try:
            db2.query(TranscriptSegment).filter(TranscriptSegment.project_id == project_id).delete()
            db2.query(Highlight).filter(Highlight.project_id == project_id, Highlight.source == "ai").delete()
            for seg in segments:
                db2.add(TranscriptSegment(project_id=project_id, **seg))
            for hl in highlight_rows:
                db2.add(hl)
            p2 = db2.get(Project, project_id)
            if p2:
                p2.status = "analyzed"
                p2.analysis_provider = provider_used
                p2.error_message = None
            db2.commit()
        finally:
            db2.close()

        return {
            "project_id": project_id,
            "transcript_segments": len(segments),
            "highlights_created": len(highlight_rows),
            "scene_cuts": len(scene_cuts),
            "provider": provider_used,
            "mode": "fast_two_stage" if fast_two_stage else "full_stream",
        }
    except Exception as exc:
        edb = SessionLocal()
        try:
            ep = edb.get(Project, project_id)
            if ep:
                ep.status = "error"
                ep.error_message = str(exc)
                edb.commit()
        finally:
            edb.close()
        raise
