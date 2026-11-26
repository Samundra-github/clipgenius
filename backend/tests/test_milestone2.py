import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.services.media_service import probe_video

SAMPLE_VIDEO = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\speed_streamlined_test.mp4")


def test_milestone2_video_processing_engine():
    assert SAMPLE_VIDEO.exists()

    with TestClient(app) as client:
        # Upload real video via multipart
        p_resp = client.post("/api/projects", json={"name": "Milestone2_Engine_Test"})
        assert p_resp.status_code == 200
        project_id = p_resp.json()["id"]

        try:
            with open(SAMPLE_VIDEO, "rb") as f:
                up = client.post(
                    f"/api/projects/{project_id}/upload",
                    files={"file": (SAMPLE_VIDEO.name, f, "video/mp4")},
                )
            assert up.status_code == 200
            proj = up.json()
            assert proj["duration_sec"] > 10.0

            # 1. Extract frame at 2.5s
            fr = client.post(f"/api/projects/{project_id}/frame", json={"timestamp_sec": 2.5})
            assert fr.status_code == 200
            fr_data = fr.json()
            frame_file = Path(fr_data["file_path"])
            assert frame_file.exists() and frame_file.stat().st_size > 2000

            # Serve frame via /api/media/file
            mf = client.get(fr_data["url"])
            assert mf.status_code == 200
            assert len(mf.content) == frame_file.stat().st_size

            # 2. Filmstrip
            fs = client.get(f"/api/projects/{project_id}/filmstrip?start=0&end=10&count=4")
            assert fs.status_code == 200
            assert len(fs.json()["items"]) == 4

            # 3. Waveform
            wf = client.get(f"/api/projects/{project_id}/waveform?start=0&end=10&bins=64")
            assert wf.status_code == 200
            peaks = wf.json()["peaks"]
            assert len(peaks) == 64
            assert all(0.0 <= p <= 1.0 for p in peaks)

            # 4. Background trim [2.0, 10.0]
            tr = client.post(
                f"/api/projects/{project_id}/trim",
                json={"start_sec": 2.0, "end_sec": 10.0},
            )
            assert tr.status_code == 200
            task = tr.json()
            task_id = task["id"]

            deadline = time.time() + 60
            while time.time() < deadline:
                t_res = client.get(f"/api/tasks/{task_id}").json()
                if t_res["status"] in ("completed", "failed", "cancelled"):
                    break
                time.sleep(0.5)

            assert t_res["status"] == "completed", f"Trim failed: {t_res}"
            assert t_res["progress"] == 100
            out_path = Path(t_res["result_json"]["file_path"])
            assert out_path.exists()

            out_meta = probe_video(out_path)
            assert abs(out_meta["duration_sec"] - 8.0) < 0.35

            # 5. Verify task retry endpoint
            retry_r = client.post(f"/api/tasks/{task_id}/retry")
            assert retry_r.status_code == 200
            deadline2 = time.time() + 60
            while time.time() < deadline2:
                t2 = client.get(f"/api/tasks/{task_id}").json()
                if t2["status"] in ("completed", "failed"):
                    break
                time.sleep(0.5)
            assert t2["status"] == "completed"
        finally:
            client.delete(f"/api/projects/{project_id}")
