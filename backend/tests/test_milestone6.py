import math
import struct
import wave
from pathlib import Path
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.media_service import probe_video
from app.services.subtitle_service import SUBTITLE_PRESETS, build_ass_file

SAMPLE_VIDEO = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\speed_streamlined_test.mp4")


def _make_sine_wav(path: Path, dur_sec: float = 3.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    sr = 16000
    n = int(sr * dur_sec)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            val = int(8000 * math.sin(2 * math.pi * 440 * i / sr))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return path


def test_milestone6_subtitles_and_audio():
    assert SAMPLE_VIDEO.exists()
    settings = get_settings()

    with TestClient(app) as client:
        p = client.post("/api/projects", json={"name": "Milestone6_Subs_Audio_Test"}).json()
        project_id = p["id"]

        try:
            with open(SAMPLE_VIDEO, "rb") as f:
                up = client.post(
                    f"/api/projects/{project_id}/upload",
                    files={"file": (SAMPLE_VIDEO.name, f, "video/mp4")},
                )
            assert up.status_code == 200

            clip = client.post(
                f"/api/projects/{project_id}/clips",
                json={"name": "Subs & Audio Test", "start_sec": 1.0, "end_sec": 12.0},
            ).json()
            clip_id = clip["id"]

            # 1. Generate word-level subtitles directly from real clip audio
            sub_res = client.post(f"/api/clips/{clip_id}/subtitles/generate?max_words=4&preset=gaming")
            assert sub_res.status_code == 200
            subs = sub_res.json()["subtitles_json"]
            assert subs["enabled"] is True
            assert len(subs["segments"]) >= 1
            for seg in subs["segments"]:
                assert 0.0 <= seg["start"] < seg["end"] <= 11.2
                assert len(seg["words"]) >= 1

            # 2. Verify all 6 presets produce valid .ass files
            for preset_name, preset_styles in SUBTITLE_PRESETS.items():
                ass_out = settings.temp_dir / f"test_{preset_name}.ass"
                cfg = {**subs, "preset": preset_name, **preset_styles}
                build_ass_file(cfg, 1080, 1920, ass_out)
                txt = ass_out.read_text(encoding="utf-8")
                assert "[V4+ Styles]" in txt and "Dialogue:" in txt

            # 3. Manual subtitle text edit
            edited_segs = list(subs["segments"])
            edited_segs[0]["text"] = "Edited viral caption!"
            patch_sub = client.patch(
                f"/api/clips/{clip_id}/subtitles",
                json={"subtitles_json": {**subs, "segments": edited_segs}},
            )
            assert patch_sub.status_code == 200
            assert patch_sub.json()["subtitles_json"]["segments"][0]["text"] == "Edited viral caption!"

            # 4. Verify trim re-synchronization shifts subtitle timestamps cleanly
            old_first_start = edited_segs[0]["start"]
            trim_patch = client.patch(
                f"/api/clips/{clip_id}",
                json={"start_sec": 2.0, "end_sec": 12.0},
            )
            assert trim_patch.status_code == 200
            new_segs = trim_patch.json()["subtitles_json"]["segments"]
            if new_segs:
                assert new_segs[0]["start"] <= old_first_start

            # 5. Background music upload + audio settings persistence
            bgm = _make_sine_wav(settings.temp_dir / "test_bgm.wav", dur_sec=4.0)
            with open(bgm, "rb") as mf:
                m_up = client.post(
                    f"/api/clips/{clip_id}/music",
                    files={"file": ("test_bgm.wav", mf, "audio/wav")},
                )
            assert m_up.status_code == 200
            audio_cfg = m_up.json()["audio_json"]
            assert audio_cfg["music_filename"] == "test_bgm.wav"
            assert Path(audio_cfg["music_path"]).exists()

            a_upd = client.patch(
                f"/api/clips/{clip_id}",
                json={
                    "audio_json": {
                        **audio_cfg,
                        "original_volume": 0.9,
                        "fade_in_sec": 0.5,
                        "fade_out_sec": 0.5,
                        "noise_reduction": True,
                        "music_volume": 0.2,
                    }
                },
            )
            assert a_upd.status_code == 200
            assert a_upd.json()["audio_json"]["noise_reduction"] is True
        finally:
            client.delete(f"/api/projects/{project_id}")
