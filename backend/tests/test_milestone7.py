import time
from pathlib import Path
import cv2
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.media_service import probe_video

SAMPLE_VIDEO = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\speed_streamlined_test.mp4")


def _wait_task(client: TestClient, task_id: str, timeout: int = 120) -> dict:
    deadline = time.time() + timeout
    res = {}
    while time.time() < deadline:
        res = client.get(f"/api/tasks/{task_id}").json()
        if res["status"] in ("completed", "failed", "cancelled"):
            return res
        time.sleep(1.0)
    return res


def test_milestone7_final_rendering_and_export():
    assert SAMPLE_VIDEO.exists()
    settings = get_settings()

    with TestClient(app) as client:
        p = client.post("/api/projects", json={"name": "Milestone7_Render_Test"}).json()
        project_id = p["id"]

        try:
            with open(SAMPLE_VIDEO, "rb") as f:
                up = client.post(
                    f"/api/projects/{project_id}/upload",
                    files={"file": (SAMPLE_VIDEO.name, f, "video/mp4")},
                )
            assert up.status_code == 200

            # 1. Create clip (Facecam Top / Gameplay Bottom) with subtitles, keyframes, audio fades
            clip = client.post(
                f"/api/projects/{project_id}/clips",
                json={
                    "name": "Render Test Vertical",
                    "start_sec": 1.0,
                    "end_sec": 6.0,
                    "layout": "facecam_top_gameplay_bottom",
                    "aspect_ratio": "9:16",
                    "split_preset": "40/60",
                    "split_ratio": 0.40,
                },
            ).json()
            clip_id = clip["id"]

            # Generate subtitles & add keyframe + audio fades
            client.post(f"/api/clips/{clip_id}/subtitles/generate?max_words=4&preset=gaming")
            client.post(
                f"/api/clips/{clip_id}/keyframes",
                json={
                    "time_sec": 0.0,
                    "target": "facecam",
                    "crop": {"x": 0.02, "y": 0.04, "w": 0.28, "h": 0.30, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                    "interpolation": "linear",
                },
            )
            client.post(
                f"/api/clips/{clip_id}/keyframes",
                json={
                    "time_sec": 4.5,
                    "target": "facecam",
                    "crop": {"x": 0.05, "y": 0.06, "w": 0.28, "h": 0.30, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                    "interpolation": "linear",
                },
            )
            clip_data = client.get(f"/api/clips/{clip_id}").json()
            client.patch(
                f"/api/clips/{clip_id}",
                json={
                    "audio_json": {
                        **clip_data["audio_json"],
                        "original_volume": 1.0,
                        "fade_in_sec": 0.4,
                        "fade_out_sec": 0.4,
                    }
                },
            )

            # Export Standard 1080x1920 MP4
            ex1 = client.post(
                f"/api/clips/{clip_id}/export",
                json={"preset": "standard", "codec": "h264", "use_hw_accel": False},
            )
            assert ex1.status_code == 200
            exp_id = ex1.json()["export"]["id"]
            t1 = _wait_task(client, ex1.json()["task"]["id"], timeout=120)
            assert t1.get("status") == "completed", f"Render 1 failed: {t1}"

            exp_rec = client.get(f"/api/exports/{exp_id}").json()
            out_mp4 = Path(exp_rec["file_path"])
            assert out_mp4.exists() and out_mp4.stat().st_size > 50_000
            meta = probe_video(out_mp4)
            assert (meta["width"], meta["height"]) == (1080, 1920)
            assert meta["video_codec"] == "h264"
            assert meta["audio_codec"] == "aac"
            assert abs(meta["duration_sec"] - 5.0) < 0.4

            # Verify mid-frame decodes non-blank pixels
            cap = cv2.VideoCapture(str(out_mp4))
            cap.set(cv2.CAP_PROP_POS_MSEC, 2500)
            ok, frame = cap.read()
            cap.release()
            assert ok and frame is not None and frame.std() > 5.0

            # Verify download endpoint returns exact MP4 bytes
            dl = client.get(f"/api/exports/{exp_id}/download")
            assert dl.status_code == 200
            assert len(dl.content) == out_mp4.stat().st_size

            # 2. Switch to Gameplay Top / Facecam Bottom and render High Quality
            client.patch(
                f"/api/clips/{clip_id}",
                json={"layout": "gameplay_top_facecam_bottom", "split_ratio": 0.65, "split_preset": "65/35"},
            )
            ex2 = client.post(
                f"/api/clips/{clip_id}/export",
                json={"preset": "high", "codec": "h264"},
            )
            assert ex2.status_code == 200
            t2 = _wait_task(client, ex2.json()["task"]["id"], timeout=120)
            assert t2.get("status") == "completed", f"Render 2 failed: {t2}"
            exp2 = client.get(f"/api/exports/{ex2.json()['export']['id']}").json()
            assert Path(exp2["file_path"]).exists()
        finally:
            client.delete(f"/api/projects/{project_id}")
