from pathlib import Path
import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.main import app

SAMPLE_VIDEO = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\8938729801b24c5a\source.mp4")
FALLBACK_VIDEO = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\speed_streamlined_test.mp4")


def test_milestone4_interactive_crop_and_layouts():
    src = SAMPLE_VIDEO if SAMPLE_VIDEO.exists() else FALLBACK_VIDEO
    assert src.exists()

    with TestClient(app) as client:
        p = client.post("/api/projects", json={"name": "Milestone4_Crop_Test"}).json()
        project_id = p["id"]

        try:
            with open(src, "rb") as f:
                up = client.post(
                    f"/api/projects/{project_id}/upload",
                    files={"file": (src.name, f, "video/mp4")},
                )
            assert up.status_code == 200

            # Create clip
            clip = client.post(
                f"/api/projects/{project_id}/clips",
                json={"name": "Layout Test", "start_sec": 5.0, "end_sec": 25.0},
            ).json()
            clip_id = clip["id"]

            # 1. Representative frame extraction & CV region detection
            det = client.post(
                f"/api/clips/{clip_id}/detect-regions",
                json={"timestamp_sec": 12.0, "apply": True},
            )
            assert det.status_code == 200
            det_data = det.json()
            assert Path(det_data["frame_path"]).exists()
            assert 0.0 <= det_data["facecam_crop"]["x"] < 1.0
            assert 0.0 <= det_data["gameplay_crop"]["x"] < 1.0

            # 2. Verify all 8 layout presets produce valid FFmpeg compositions
            layouts = [
                "facecam_top_gameplay_bottom",
                "gameplay_top_facecam_bottom",
                "facecam_left_gameplay_right",
                "gameplay_left_facecam_right",
                "fullscreen_gameplay",
                "fullscreen_facecam",
                "facecam_overlay_gameplay",
                "custom",
            ]
            for lay in layouts:
                pr = client.post(
                    f"/api/clips/{clip_id}/preview-frame",
                    json={"timestamp_sec": 12.0, "layout": lay},
                )
                assert pr.status_code == 200, f"Layout {lay} failed: {pr.text}"
                img_path = Path(pr.json()["file_path"])
                assert img_path.exists()
                im = cv2.imread(str(img_path))
                assert im is not None and im.shape[:2] == (1920, 1080)

            # 3. Verify manual crop adjustments measurably change rendered FFmpeg output
            pr_a = client.post(
                f"/api/clips/{clip_id}/preview-frame",
                json={
                    "timestamp_sec": 12.0,
                    "layout": "facecam_top_gameplay_bottom",
                    "facecam_crop": {"x": 0.0, "y": 0.0, "w": 0.3, "h": 0.3, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                    "gameplay_crop": {"x": 0.2, "y": 0.2, "w": 0.6, "h": 0.6, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                },
            ).json()
            pr_b = client.post(
                f"/api/clips/{clip_id}/preview-frame",
                json={
                    "timestamp_sec": 12.0,
                    "layout": "facecam_top_gameplay_bottom",
                    "facecam_crop": {"x": 0.55, "y": 0.55, "w": 0.4, "h": 0.4, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                    "gameplay_crop": {"x": 0.0, "y": 0.0, "w": 0.5, "h": 0.5, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                },
            ).json()
            im_a = cv2.imread(pr_a["file_path"])
            im_b = cv2.imread(pr_b["file_path"])
            diff = float(np.mean(np.abs(im_a.astype(np.float32) - im_b.astype(np.float32))))
            assert diff > 2.0, f"Expected crop change to alter FFmpeg output, got mean diff={diff}"
        finally:
            client.delete(f"/api/projects/{project_id}")
