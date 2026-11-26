import json
import math
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.services.media_service import probe_video

SAMPLE_VIDEO = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\speed_streamlined_test.mp4")


def test_milestone1_foundation_and_chunked_upload():
    assert SAMPLE_VIDEO.exists(), f"Sample video missing: {SAMPLE_VIDEO}"
    expected_meta = probe_video(SAMPLE_VIDEO)

    with TestClient(app) as client:
        # 1. Health check
        r = client.get("/api/health")
        assert r.status_code == 200
        h = r.json()
        assert h["status"] == "ok"
        assert "ffmpeg" in h and h["ffmpeg"] != "unavailable"
        assert "libx264" in h["hardware_encoders"]

        # 2. Templates & Settings
        r_tpl = client.get("/api/templates")
        assert r_tpl.status_code == 200
        assert len(r_tpl.json()) >= 4

        r_set = client.get("/api/settings")
        assert r_set.status_code == 200
        assert "detected_encoders" in r_set.json()

        # 3. Chunked upload of real MP4
        total_bytes = SAMPLE_VIDEO.stat().st_size
        chunk_size = 4 * 1024 * 1024  # 4 MB chunks
        total_chunks = math.ceil(total_bytes / chunk_size)

        init_resp = client.post(
            "/api/uploads/init",
            json={
                "filename": SAMPLE_VIDEO.name,
                "total_size": total_bytes,
                "total_chunks": total_chunks,
                "project_name": "Milestone1_Test_Project",
            },
        )
        assert init_resp.status_code == 200
        init_data = init_resp.json()
        upload_id = init_data["upload_id"]
        project_id = init_data["project_id"]

        with open(SAMPLE_VIDEO, "rb") as f:
            for idx in range(total_chunks):
                chunk = f.read(chunk_size)
                put_r = client.put(
                    f"/api/uploads/{upload_id}/chunk?index={idx}",
                    files={"file": (f"chunk_{idx}.part", chunk, "application/octet-stream")},
                )
                assert put_r.status_code == 200

        comp_r = client.post(f"/api/uploads/{upload_id}/complete")
        assert comp_r.status_code == 200
        proj = comp_r.json()

        assert proj["status"] == "ready"
        assert proj["width"] == expected_meta["width"]
        assert proj["height"] == expected_meta["height"]
        assert abs(proj["duration_sec"] - expected_meta["duration_sec"]) < 0.05
        assert proj["file_size_bytes"] == total_bytes

        # 4. Range streaming (206 Partial Content)
        stream_r = client.get(
            f"/api/media/video/{project_id}",
            headers={"Range": "bytes=0-1023"},
        )
        assert stream_r.status_code == 206
        assert len(stream_r.content) == 1024

        # 5. Rename & Reopen persistence
        ren_r = client.patch(
            f"/api/projects/{project_id}",
            json={"name": "Milestone1_Renamed_Project"},
        )
        assert ren_r.status_code == 200
        assert ren_r.json()["name"] == "Milestone1_Renamed_Project"

        # 6. Dashboard stats
        dash_r = client.get("/api/dashboard/stats")
        assert dash_r.status_code == 200
        assert dash_r.json()["total_projects"] >= 1

        # 7. URL validation error handling
        bad_url = client.post(
            "/api/projects/import-url",
            json={"url": "not-a-valid-url"},
        )
        assert bad_url.status_code == 400

        # Cleanup created test project
        del_r = client.delete(f"/api/projects/{project_id}")
        assert del_r.status_code == 200

    # Verify reopening fresh TestClient retains DB consistency
    with TestClient(app) as client2:
        r_missing = client2.get(f"/api/projects/{project_id}")
        assert r_missing.status_code == 404
