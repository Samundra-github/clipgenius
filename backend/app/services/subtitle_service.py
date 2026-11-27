import re
import uuid
from pathlib import Path
from typing import Any, Dict, List

from app.config import get_settings
from app.models.entities import ClipProject, Project, TranscriptSegment
from app.services.video_engine import extract_audio_wav

SUBTITLE_PRESETS: Dict[str, Dict[str, Any]] = {
    "gaming": {
        "font_family": "Arial",
        "font_size": 60,
        "primary_color": "#FFFFFF",
        "highlight_color": "#FACC15",
        "outline_color": "#000000",
        "outline_width": 5,
        "shadow_depth": 2,
        "bg_enabled": False,
        "bg_color": "#000000",
        "bg_opacity": 0.65,
        "position_y": 0.72,
        "safe_area": True,
        "animation": "pop",
        "word_highlight": True,
    },
    "bold_viral": {
        "font_family": "Impact",
        "font_size": 72,
        "primary_color": "#FFFFFF",
        "highlight_color": "#22C55E",
        "outline_color": "#000000",
        "outline_width": 6,
        "shadow_depth": 3,
        "bg_enabled": False,
        "bg_color": "#000000",
        "bg_opacity": 0.7,
        "position_y": 0.54,
        "safe_area": True,
        "animation": "pop",
        "word_highlight": True,
    },
    "minimal": {
        "font_family": "Arial",
        "font_size": 46,
        "primary_color": "#F4F4F5",
        "highlight_color": "#A78BFA",
        "outline_color": "#18181B",
        "outline_width": 2,
        "shadow_depth": 1,
        "bg_enabled": False,
        "bg_color": "#000000",
        "bg_opacity": 0.5,
        "position_y": 0.78,
        "safe_area": True,
        "animation": "none",
        "word_highlight": False,
    },
    "podcast": {
        "font_family": "Arial",
        "font_size": 52,
        "primary_color": "#FFFFFF",
        "highlight_color": "#60A5FA",
        "outline_color": "#000000",
        "outline_width": 2,
        "shadow_depth": 0,
        "bg_enabled": True,
        "bg_color": "#09090B",
        "bg_opacity": 0.75,
        "position_y": 0.75,
        "safe_area": True,
        "animation": "none",
        "word_highlight": True,
    },
    "word_by_word": {
        "font_family": "Arial",
        "font_size": 68,
        "primary_color": "#FFFFFF",
        "highlight_color": "#F43F5E",
        "outline_color": "#000000",
        "outline_width": 5,
        "shadow_depth": 2,
        "bg_enabled": False,
        "bg_color": "#000000",
        "bg_opacity": 0.65,
        "position_y": 0.58,
        "safe_area": True,
        "animation": "pop",
        "word_highlight": True,
    },
}


def _auto_punctuate(text: str) -> str:
    t = re.sub(r"\s+", " ", text.strip())
    if not t:
        return t
    t = t[0].upper() + t[1:]
    if t[-1] not in ".!?":
        t += "."
    return t


def _group_words_into_segments(
    words: List[Dict[str, Any]],
    max_words: int = 4,
) -> List[Dict[str, Any]]:
    if not words:
        return []
    out: List[Dict[str, Any]] = []
    buf: List[Dict[str, Any]] = []
    for w in words:
        buf.append(w)
        txt = str(w["word"]).strip()
        ends_sentence = txt.endswith((".", "!", "?"))
        if len(buf) >= max_words or ends_sentence:
            out.append({
                "id": uuid.uuid4().hex[:10],
                "start": round(float(buf[0]["start"]), 3),
                "end": round(max(float(buf[0]["start"]) + 0.15, float(buf[-1]["end"])), 3),
                "text": _auto_punctuate(" ".join(str(x["word"]).strip() for x in buf)),
                "words": [
                    {"word": str(x["word"]).strip(), "start": round(float(x["start"]), 3), "end": round(float(x["end"]), 3)}
                    for x in buf
                ],
            })
            buf = []
    if buf:
        out.append({
            "id": uuid.uuid4().hex[:10],
            "start": round(float(buf[0]["start"]), 3),
            "end": round(max(float(buf[0]["start"]) + 0.15, float(buf[-1]["end"])), 3),
            "text": _auto_punctuate(" ".join(str(x["word"]).strip() for x in buf)),
            "words": [
                {"word": str(x["word"]).strip(), "start": round(float(x["start"]), 3), "end": round(float(x["end"]), 3)}
                for x in buf
            ],
        })
    return out


def generate_clip_subtitles(
    db,
    clip: ClipProject,
    proj: Project,
    max_words_per_line: int = 4,
) -> Dict[str, Any]:
    settings = get_settings()
    segs = (
        db.query(TranscriptSegment)
        .filter(
            TranscriptSegment.project_id == proj.id,
            TranscriptSegment.end_sec >= clip.start_sec,
            TranscriptSegment.start_sec <= clip.end_sec,
        )
        .order_by(TranscriptSegment.start_sec.asc())
        .all()
    )

    clip_words: List[Dict[str, Any]] = []
    clip_dur = max(0.2, clip.end_sec - clip.start_sec)

    if segs:
        for seg in segs:
            if seg.words_json:
                for w in seg.words_json:
                    ws = float(w.get("start", seg.start_sec))
                    we = float(w.get("end", seg.end_sec))
                    if we >= clip.start_sec and ws <= clip.end_sec:
                        rel_s = max(0.0, ws - clip.start_sec)
                        rel_e = min(clip_dur, max(rel_s + 0.08, we - clip.start_sec))
                        clip_words.append({"word": w["word"], "start": rel_s, "end": rel_e})
            else:
                tokens = seg.text.split()
                if tokens:
                    dt = max(0.1, seg.end_sec - seg.start_sec) / len(tokens)
                    for i, tok in enumerate(tokens):
                        ws = seg.start_sec + i * dt
                        we = ws + dt
                        if we >= clip.start_sec and ws <= clip.end_sec:
                            rel_s = max(0.0, ws - clip.start_sec)
                            rel_e = min(clip_dur, max(rel_s + 0.08, we - clip.start_sec))
                            clip_words.append({"word": tok, "start": rel_s, "end": rel_e})
    elif proj.file_path and proj.audio_codec:
        # Direct Whisper transcription on the clip audio slice
        import whisper

        slice_wav = settings.temp_dir / f"sub_slice_{clip.id}.wav"
        extract_audio_wav(proj.file_path, slice_wav, sample_rate=16000)
        model = whisper.load_model(settings.WHISPER_MODEL or "tiny", device=settings.WHISPER_DEVICE)
        import wave
        import numpy as np

        with wave.open(str(slice_wav), "rb") as wf:
            sr = wf.getframerate()
            wf.setpos(min(int(clip.start_sec * sr), max(0, wf.getnframes() - 1)))
            raw = wf.readframes(int(clip_dur * sr))
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if len(arr) > sr * 0.2:
            res = model.transcribe(arr, word_timestamps=True, fp16=False, verbose=False)
            for s in res.get("segments", []):
                for w in s.get("words", []) or []:
                    wt = (w.get("word") or "").strip()
                    if wt:
                        rs = max(0.0, float(w["start"]))
                        re_t = min(clip_dur, max(rs + 0.08, float(w["end"])))
                        clip_words.append({"word": wt, "start": rs, "end": re_t})

    grouped = _group_words_into_segments(clip_words, max_words=max_words_per_line)
    sub_cfg = dict(clip.subtitles_json or {})
    sub_cfg["segments"] = grouped
    sub_cfg["enabled"] = True
    return sub_cfg


def sync_segment_words_with_text(seg: Dict[str, Any]) -> Dict[str, Any]:
    """Ensures word-level timestamps stay synchronized whenever a user edits seg['text']."""
    raw_text = re.sub(r"\s+", " ", str(seg.get("text") or "").strip())
    if not raw_text:
        return {**seg, "text": "", "words": []}

    new_tokens = raw_text.split(" ")
    old_words = list(seg.get("words") or [])
    old_tokens = [str(w.get("word") or "").strip() for w in old_words if str(w.get("word") or "").strip()]

    if old_tokens == new_tokens:
        return {**seg, "text": raw_text}

    seg_start = float(seg.get("start", 0.0))
    seg_end = max(seg_start + 0.15, float(seg.get("end", seg_start + 0.5)))

    if len(old_words) == len(new_tokens) and len(old_words) > 0:
        synced_words = [
            {
                "word": tok,
                "start": round(float(old_words[i].get("start", seg_start)), 3),
                "end": round(float(old_words[i].get("end", seg_end)), 3),
            }
            for i, tok in enumerate(new_tokens)
        ]
        return {**seg, "text": raw_text, "words": synced_words}

    # Distribute [seg_start, seg_end] across edited tokens proportionally by character weight
    weights = [max(1, len(tok)) for tok in new_tokens]
    total_w = float(sum(weights))
    span = seg_end - seg_start
    synced_words = []
    cur = seg_start
    for tok, w in zip(new_tokens, weights):
        dur = span * (w / total_w)
        nxt = min(seg_end, cur + dur)
        synced_words.append({
            "word": tok,
            "start": round(cur, 3),
            "end": round(max(cur + 0.06, nxt), 3),
        })
        cur = nxt
    if synced_words:
        synced_words[-1]["end"] = round(seg_end, 3)

    return {**seg, "text": raw_text, "words": synced_words}


def normalize_subtitles_json(subtitles_json: Dict[str, Any]) -> Dict[str, Any]:
    raw_segs = subtitles_json.get("segments") or []
    synced = [sync_segment_words_with_text(s) for s in raw_segs]
    synced = [s for s in synced if s.get("text")]
    return {**subtitles_json, "segments": synced}


def resync_subtitles_for_trim(
    subtitles_json: Dict[str, Any],
    old_start: float,
    new_start: float,
    new_end: float,
) -> Dict[str, Any]:
    delta = new_start - old_start
    new_dur = max(0.2, new_end - new_start)
    updated_segs: List[Dict[str, Any]] = []
    for seg in subtitles_json.get("segments", []):
        s = float(seg["start"]) - delta
        e = float(seg["end"]) - delta
        if e <= 0.0 or s >= new_dur:
            continue
        s = round(max(0.0, s), 3)
        e = round(min(new_dur, max(s + 0.1, e)), 3)
        words = []
        for w in seg.get("words", []):
            ws = float(w["start"]) - delta
            we = float(w["end"]) - delta
            if we <= 0.0 or ws >= new_dur:
                continue
            ws = round(max(0.0, ws), 3)
            we = round(min(new_dur, max(ws + 0.06, we)), 3)
            words.append({"word": w["word"], "start": ws, "end": we})
        updated_segs.append({**seg, "start": s, "end": e, "words": words})
    return {**subtitles_json, "segments": updated_segs}


def _hex_to_ass_color(hex_color: str, alpha_0_1: float = 1.0) -> str:
    c = hex_color.lstrip("#")
    if len(c) != 6:
        c = "FFFFFF"
    r, g, b = c[0:2], c[2:4], c[4:6]
    # ASS alpha: 00 = opaque, FF = transparent
    a_val = max(0, min(255, int(round((1.0 - alpha_0_1) * 255))))
    return f"&H{a_val:02X}{b.upper()}{g.upper()}{r.upper()}"


def _ass_time(sec: float) -> str:
    s = max(0.0, float(sec))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    rem = s % 60
    return f"{h}:{m:02d}:{rem:05.2f}"


def _escape_ass_text(txt: str) -> str:
    return txt.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def build_ass_file(
    subtitles_config: Dict[str, Any],
    out_w: int,
    out_h: int,
    out_ass_path: str | Path,
) -> Path:
    out = Path(out_ass_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    font = str(subtitles_config.get("font_family", "Arial"))
    font_size = int(subtitles_config.get("font_size", 58))
    primary_c = _hex_to_ass_color(str(subtitles_config.get("primary_color", "#FFFFFF")), 1.0)
    highlight_c = _hex_to_ass_color(str(subtitles_config.get("highlight_color", "#FACC15")), 1.0)
    outline_c = _hex_to_ass_color(str(subtitles_config.get("outline_color", "#000000")), 1.0)
    bg_enabled = bool(subtitles_config.get("bg_enabled", False))
    bg_opacity = float(subtitles_config.get("bg_opacity", 0.65))
    bg_c = _hex_to_ass_color(str(subtitles_config.get("bg_color", "#000000")), bg_opacity)

    outline_w = int(subtitles_config.get("outline_width", 4))
    shadow = int(subtitles_config.get("shadow_depth", 2))
    border_style = 3 if bg_enabled else 1
    back_color = bg_c if bg_enabled else "&H80000000"

    pos_y = float(subtitles_config.get("position_y", 0.72))
    if subtitles_config.get("safe_area", True):
        pos_y = max(0.14, min(0.84, pos_y))
    margin_v = max(24, int((1.0 - pos_y) * out_h))
    margin_lr = max(48, int(out_w * 0.08))

    header = f"""[Script Info]
Title: ClipGenius AI Subtitles
ScriptType: v4.00+
PlayResX: {out_w}
PlayResY: {out_h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{font_size},{primary_c},{highlight_c},{outline_c},{back_color},-1,0,0,0,100,100,0,0,{border_style},{outline_w},{shadow},2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    word_hl = bool(subtitles_config.get("word_highlight", True))
    pop_anim = subtitles_config.get("animation", "pop") == "pop"
    preset = subtitles_config.get("preset", "gaming")

    for raw_seg in subtitles_config.get("segments", []):
        seg = sync_segment_words_with_text(raw_seg)
        if not seg.get("text"):
            continue
        words = seg.get("words") or []
        if preset == "word_by_word" and words:
            for w in words:
                anim_tag = r"{\fscx85\fscy85\t(0,80,\fscx108\fscy108)\t(80,150,\fscx100\fscy100)}" if pop_anim else ""
                txt = f"{anim_tag}{{\\c{highlight_c}}}{_escape_ass_text(w['word'])}"
                lines.append(f"Dialogue: 0,{_ass_time(w['start'])},{_ass_time(w['end'])},Default,,0,0,0,,{txt}\n")
        elif word_hl and words:
            for active_idx, w in enumerate(words):
                parts = []
                for j, wj in enumerate(words):
                    safe_w = _escape_ass_text(wj["word"])
                    if j == active_idx:
                        parts.append(f"{{\\c{highlight_c}}}{safe_w}{{\\c{primary_c}}}")
                    else:
                        parts.append(safe_w)
                anim_tag = r"{\fscx95\fscy95\t(0,70,\fscx103\fscy103)\t(70,130,\fscx100\fscy100)}" if (pop_anim and active_idx == 0) else ""
                lines.append(
                    f"Dialogue: 0,{_ass_time(w['start'])},{_ass_time(w['end'])},Default,,0,0,0,,{anim_tag}{' '.join(parts)}\n"
                )
        else:
            anim_tag = r"{\fscx92\fscy92\t(0,90,\fscx100\fscy100)}" if pop_anim else ""
            lines.append(
                f"Dialogue: 0,{_ass_time(seg['start'])},{_ass_time(seg['end'])},Default,,0,0,0,,{anim_tag}{_escape_ass_text(seg['text'])}\n"
            )

    out.write_text("".join(lines), encoding="utf-8")
    return out
