import time
from pathlib import Path
import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.crop_tracker import interpolate_crop


def _create_moving_facecam_video(out_path: Path) -> Path:
    """Creates an 8-second synthetic stream where a real face/webcam box moves at t=4.0s."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    w, h, fps = 640, 360, 15
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_path), fourcc, fps, (w, h))

    # Draw bright distinct webcam card with high-contrast features
    for i in range(fps * 8):
        t = i / fps
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        frame[:] = (35, 45, 70)
        # Background gameplay pattern
        gx = int((i * 8) % (w - 80))
        cv2.rectangle(frame, (gx, 140), (gx + 70, 210), (40, 200, 90), -1)

        # Facecam moves from top-left (t < 4s) to bottom-right (t >= 4s)
        cam_x, cam_y = (20, 20) if t < 4.0 else (440, 210)
        cv2.rectangle(frame, (cam_x, cam_y), (cam_x + 160, cam_y + 120), (220, 180, 250), -1)
        cv2.circle(frame, (cam_x + 80, cam_y + 55), 32, (90, 50, 190), -1)
        cv2.circle(frame, (cam_x + 68, cam_y + 48), 6, (255, 255, 255), -1)
        cv2.circle(frame, (cam_x + 92, cam_y + 48), 6, (255, 255, 255), -1)
        writer.write(frame)
    writer.release()
    return out_path


def test_milestone5_dynamic_tracking_and_keyframes():
    settings = get_settings()
    synth_video = settings.temp_dir / "synth_moving_cam.mp4"
    _create_moving_facecam_video(synth_video)

    with TestClient(app) as client:
        p = client.post("/api/projects", json={"name": "Milestone5_Tracking_Test"}).json()
        project_id = p["id"]
        try:
            with open(synth_video, "rb") as f:
                up = client.post(
                    f"/api/projects/{project_id}/upload",
                    files={"file": ("synth_moving_cam.mp4", f, "video/mp4")},
                )
            assert up.status_code == 200

            clip = client.post(
                f"/api/projects/{project_id}/clips",
                json={"name": "Tracking Test", "start_sec": 0.0, "end_sec": 8.0},
            ).json()
            clip_id = clip["id"]

            # Pin facecam to top-left initial box
            init_fc = {"x": 0.03, "y": 0.05, "w": 0.25, "h": 0.34, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0}
            client.patch(f"/api/clips/{clip_id}", json={"facecam_crop_json": init_fc})

            # Run dynamic tracking
            tr = client.post(f"/api/clips/{clip_id}/track")
            assert tr.status_code == 200
            task_id = tr.json()["id"]

            deadline = time.time() + 45
            t_res = {}
            while time.time() < deadline:
                t_res = client.get(f"/api/tasks/{task_id}").json()
                if t_res["status"] in ("completed", "failed"):
                    break
                time.sleep(0.4)
            assert t_res["status"] == "completed", f"Tracking failed: {t_res}"
            result = t_res["result_json"]
            assert len(result["warnings"]) >= 1, "Expected low-confidence warning after cam moved at 4.0s"

            # Verify user crop was NOT silently overwritten
            c_after = client.get(f"/api/clips/{clip_id}").json()
            assert c_after["facecam_crop_json"]["x"] == 0.03
            assert len(c_after["tracking_warnings_json"]) >= 1

            # Add manual keyframe & accept suggestions
            kf_add = client.post(
                f"/api/clips/{clip_id}/keyframes",
                json={"time_sec": 0.0, "target": "facecam", "crop": init_fc, "interpolation": "linear"},
            )
            assert kf_add.status_code == 200
            kf_end = client.post(
                f"/api/clips/{clip_id}/keyframes",
                json={
                    "time_sec": 4.0,
                    "target": "facecam",
                    "crop": {"x": 0.68, "y": 0.58, "w": 0.25, "h": 0.34, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                    "interpolation": "linear",
                },
            )
            assert kf_end.status_code == 200
            kfs = kf_end.json()["keyframes_json"]
            assert len(kfs) == 2

            # Verify linear interpolation at t=2.0s
            mid = interpolate_crop(init_fc, kfs, "facecam", 2.0)
            assert abs(mid["x"] - 0.355) < 0.01

            # Delete first keyframe & confirm persistence
            kf_del = client.delete(f"/api/clips/{clip_id}/keyframes/{kfs[0]['id']}")
            assert kf_del.status_code == 200
            assert len(kf_del.json()["keyframes_json"]) == 1
        finally:
            client.delete(f"/api/projects/{project_id}")
