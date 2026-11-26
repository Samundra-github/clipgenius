from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def build_audio_filtergraph(
    has_source_audio: bool,
    audio_cfg: Dict[str, Any],
    clip_duration: float,
    start_input_idx: int = 0,
    music_input_idx: Optional[int] = None,
) -> Tuple[str, Optional[str]]:
    """
    Builds FFmpeg filter_complex audio chain for original volume, mute, noise reduction,
    fade-in/out, sync offset, and optional user-uploaded background music.
    Returns (filter_str_fragment, final_audio_label_or_None).
    """
    muted = bool(audio_cfg.get("muted", False))
    orig_vol = 0.0 if muted else max(0.0, min(3.0, float(audio_cfg.get("original_volume", 1.0))))
    fade_in = max(0.0, min(clip_duration / 2.0, float(audio_cfg.get("fade_in_sec", 0.0))))
    fade_out = max(0.0, min(clip_duration / 2.0, float(audio_cfg.get("fade_out_sec", 0.0))))
    noise_red = bool(audio_cfg.get("noise_reduction", False))
    sync_ms = int(audio_cfg.get("sync_offset_ms", 0))
    music_path = audio_cfg.get("music_path")
    music_vol = max(0.0, min(2.0, float(audio_cfg.get("music_volume", 0.25))))
    has_music = bool(music_input_idx is not None and music_path and Path(music_path).exists() and music_vol > 0.0)

    if not has_source_audio and not has_music:
        return "", None

    parts: List[str] = []

    if has_source_audio:
        src_chain = ["aresample=async=1:first_pts=0"]
        if sync_ms > 0:
            src_chain.append(f"adelay={sync_ms}|{sync_ms}")
        elif sync_ms < 0:
            trim_s = abs(sync_ms) / 1000.0
            src_chain.append(f"atrim=start={trim_s:.3f},asetpts=PTS-STARTPTS")
        if noise_red and not muted:
            src_chain.append("afftdn=nf=-25")
        src_chain.append(f"volume={orig_vol:.3f}")
        if not has_music:
            if fade_in > 0:
                src_chain.append(f"afade=t=in:st=0:d={fade_in:.3f}")
            if fade_out > 0:
                st = max(0.0, clip_duration - fade_out)
                src_chain.append(f"afade=t=out:st={st:.3f}:d={fade_out:.3f}")
        parts.append(f"[{start_input_idx}:a]{','.join(src_chain)}[a_orig]")

    if has_music:
        m_chain = [
            f"atrim=0:{clip_duration:.3f}",
            "asetpts=PTS-STARTPTS",
            f"volume={music_vol:.3f}",
        ]
        parts.append(f"[{music_input_idx}:a]{','.join(m_chain)}[a_mus]")

    if has_source_audio and has_music:
        mix_chain = ["amix=inputs=2:duration=first:dropout_transition=2:normalize=0"]
        if fade_in > 0:
            mix_chain.append(f"afade=t=in:st=0:d={fade_in:.3f}")
        if fade_out > 0:
            st = max(0.0, clip_duration - fade_out)
            mix_chain.append(f"afade=t=out:st={st:.3f}:d={fade_out:.3f}")
        parts.append(f"[a_orig][a_mus]{','.join(mix_chain)}[a_out]")
        return ";".join(parts), "a_out"

    if has_music and not has_source_audio:
        m_post = ["anull"]
        if fade_in > 0:
            m_post.append(f"afade=t=in:st=0:d={fade_in:.3f}")
        if fade_out > 0:
            st = max(0.0, clip_duration - fade_out)
            m_post.append(f"afade=t=out:st={st:.3f}:d={fade_out:.3f}")
        parts.append(f"[a_mus]{','.join(m_post)}[a_out]")
        return ";".join(parts), "a_out"

    return ";".join(parts), "a_orig"
