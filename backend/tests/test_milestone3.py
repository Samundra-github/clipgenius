import subprocess
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.media_service import probe_video

SOURCE_75M = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\b9fa4883c05f462b\source.mp4")


def _ensure_30m_livestream() -> Path:
    settings = get_settings()
    out = settings.temp_dir / "livestream_30m.mp4"
    if out.exists() and out.stat().st_size > 10_000_000:
        meta = probe_video(out)
        if meta["duration_sec"] >= 1790.0:
            return out

    assert SOURCE_75M.exists(), f"Source livestream missing: {SOURCE_75M}"
    cmd = [
        settings.FFMPEG_BIN,
        "-y",
        "-ss",
        "0",
        "-t",
        "1800",
        "-i",
        str(SOURCE_75M),
        "-c",
        "copy",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, f"Failed to slice 30m livestream: {proc.stderr}"
    return out


def test_milestone3_ai_viral_detection_30min_livestream():
    video_30m = _ensure_30m_livestream()
    meta = probe_video(video_30m)
    assert meta["duration_sec"] >= 1790.0

    with TestClient(app) as client:
        p_resp = client.post("/api/projects", json={"name": "Milestone3_30m_Livestream"})
        assert p_resp.status_code == 200
        project_id = p_resp.json()["id"]

        try:
            with open(video_30m, "rb") as f:
                up = client.post(
                    f"/api/projects/{project_id}/upload",
                    files={"file": ("livestream_30m.mp4", f, "video/mp4")},
                )
            assert up.status_code == 200
            assert up.json()["duration_sec"] >= 1790.0

            # Run full AI viral moment analysis on the 30-minute recording
            an = client.post(
                f"/api/projects/{project_id}/analyze",
                json={"target_duration": 45.0, "max_highlights": 6, "whisper_model": "tiny"},
            )
            assert an.status_code == 200
            task_id = an.json()["id"]

            deadline = time.time() + 480
            t_res = {}
            while time.time() < deadline:
                t_res = client.get(f"/api/tasks/{task_id}").json()
                if t_res["status"] in ("completed", "failed", "cancelled"):
                    break
                time.sleep(2.0)

            assert t_res.get("status") == "completed", f"30m AI analysis failed: {t_res}"
            assert t_res["result_json"]["highlights_created"] >= 3

            # Verify Whisper transcript persisted across the recording
            tr = client.get(f"/api/projects/{project_id}/transcript")
            assert tr.status_code == 200
            segs = tr.json()
            assert len(segs) >= 10
            assert any(s["end_sec"] > 600.0 for s in segs), "Transcript should span past 10 minutes"

            # Verify highlights & sorting modes
            hl_score = client.get(f"/api/projects/{project_id}/highlights?sort=score").json()
            assert len(hl_score) >= 3
            scores = [h["ai_score"] for h in hl_score]
            assert scores == sorted(scores, reverse=True)

            for h in hl_score:
                assert 0.0 <= h["start_sec"] < h["end_sec"] <= meta["duration_sec"] + 0.5
                assert 0.0 <= h["ai_score"] <= 100.0
                assert h["reason"]
                assert h["transcript_preview"]
                assert h["thumbnail_path"] and Path(h["thumbnail_path"]).exists()

            hl_earliest = client.get(f"/api/projects/{project_id}/highlights?sort=earliest").json()
            starts = [h["start_sec"] for h in hl_earliest]
            assert starts == sorted(starts)

            # Manual highlight creation + timestamp update
            man = client.post(
                f"/api/projects/{project_id}/highlights",
                json={"start_sec": 120.0, "end_sec": 165.0, "title": "Manual Clutch Moment"},
            )
            assert man.status_code == 200
            man_id = man.json()["id"]

            upd = client.patch(
                f"/api/highlights/{man_id}",
                json={"start_sec": 122.0, "end_sec": 160.0, "selected": True},
            )
            assert upd.status_code == 200
            assert upd.json()["duration_sec"] == 38.0
            assert upd.json()["selected"] is True
        finally:
            client.delete(f"/api/projects/{project_id}")
