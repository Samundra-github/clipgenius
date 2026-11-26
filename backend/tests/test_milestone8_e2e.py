import math
import subprocess
import time
from pathlib import Path

import cv2
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.media_service import probe_video
from app.services.video_engine import cleanup_temp_files

SOURCE_75M = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\b9fa4883c05f462b\source.mp4")
SHORT_SAMPLE = Path(r"d:\YouTube\AI\AI Video Clipper\backend\data\speed_streamlined_test.mp4")


def _wait_task(client: TestClient, task_id: str, timeout: int = 480) -> dict:
    deadline = time.time() + timeout
    res = {}
    while time.time() < deadline:
        res = client.get(f"/api/tasks/{task_id}").json()
        if res["status"] in ("completed", "failed", "cancelled"):
            return res
        time.sleep(1.5)
    return res


def test_milestone8_full_e2e_30m_livestream_and_security():
    settings = get_settings()
    livestream_30m = settings.temp_dir / "livestream_30m.mp4"
    assert livestream_30m.exists(), "Run test_milestone3 or ensure livestream_30m.mp4 exists"

    # 1. Complete 23-point workflow on real 30-minute livestream
    with TestClient(app) as client:
        # Chunked upload of 30m livestream (248MB / ~97MB slice)
        total_bytes = livestream_30m.stat().st_size
        chunk_size = 8 * 1024 * 1024
        total_chunks = math.ceil(total_bytes / chunk_size)

        init = client.post(
            "/api/uploads/init",
            json={
                "filename": "livestream_30m.mp4",
                "total_size": total_bytes,
                "total_chunks": total_chunks,
                "project_name": "E2E_30m_Livestream",
            },
        ).json()
        upload_id = init["upload_id"]
        project_id = init["project_id"]

        with open(livestream_30m, "rb") as f:
            for idx in range(total_chunks):
                chunk = f.read(chunk_size)
                r = client.put(
                    f"/api/uploads/{upload_id}/chunk?index={idx}",
                    files={"file": (f"c{idx}.part", chunk, "application/octet-stream")},
                )
                assert r.status_code == 200

        proj = client.post(f"/api/uploads/{upload_id}/complete").json()
        assert proj["duration_sec"] >= 1790.0

        # Full 30-min AI analysis
        an = client.post(
            f"/api/projects/{project_id}/analyze",
            json={"target_duration": 30.0, "max_highlights": 5, "whisper_model": "tiny"},
        ).json()
        t_an = _wait_task(client, an["id"], timeout=480)
        assert t_an["status"] == "completed", f"E2E 30m analysis failed: {t_an}"

        hls = client.get(f"/api/projects/{project_id}/highlights?sort=score").json()
        assert len(hls) >= 3

        # Create 3 clips across distinct layouts
        layouts_to_test = [
            ("facecam_top_gameplay_bottom", "40/60", 0.40),
            ("gameplay_top_facecam_bottom", "60/40", 0.60),
            ("facecam_left_gameplay_right", "50/50", 0.50),
        ]
        created_clip_ids = []
        created_export_ids = []

        for idx, (lay, sp, sr) in enumerate(layouts_to_test):
            hl = hls[min(idx, len(hls) - 1)]
            # Keep export segments snappy (10s) for fast E2E verification while still exercising real clip pipeline
            c_start = hl["start_sec"]
            c_end = min(hl["end_sec"], c_start + 10.0)
            clip = client.post(
                f"/api/projects/{project_id}/clips",
                json={
                    "highlight_id": hl["id"],
                    "name": f"E2E Clip {idx+1}",
                    "start_sec": c_start,
                    "end_sec": c_end,
                    "layout": lay,
                    "aspect_ratio": "9:16",
                    "split_preset": sp,
                    "split_ratio": sr,
                },
            ).json()
            cid = clip["id"]
            created_clip_ids.append(cid)

            # Detect regions + manual crop adjustment
            det = client.post(f"/api/clips/{cid}/detect-regions", json={"apply": False}).json()
            assert Path(det["frame_path"]).exists()

            client.patch(
                f"/api/clips/{cid}",
                json={
                    "facecam_crop_json": {"x": 0.04, "y": 0.05, "w": 0.28, "h": 0.30, "zoom": 1.1, "pan_x": 0.0, "pan_y": 0.0},
                    "gameplay_crop_json": {"x": 0.18, "y": 0.02, "w": 0.64, "h": 0.96, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                },
            )

            # Dynamic tracking + manual keyframe
            tr_t = client.post(f"/api/clips/{cid}/track").json()
            tr_res = _wait_task(client, tr_t["id"], timeout=120)
            assert tr_res["status"] == "completed"

            client.post(
                f"/api/clips/{cid}/keyframes",
                json={
                    "time_sec": 0.0,
                    "target": "facecam",
                    "crop": {"x": 0.04, "y": 0.05, "w": 0.28, "h": 0.30, "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
                    "interpolation": "linear",
                },
            )

            # Subtitles generation + style + manual edit
            sub_c = client.post(f"/api/clips/{cid}/subtitles/generate?max_words=4&preset=bold_viral").json()
            subs = sub_c["subtitles_json"]
            if subs.get("segments"):
                subs["segments"][0]["text"] = "E2E Verified Caption!"
                client.patch(f"/api/clips/{cid}/subtitles", json={"subtitles_json": subs})

            # Audio fade settings
            c_latest = client.get(f"/api/clips/{cid}").json()
            client.patch(
                f"/api/clips/{cid}",
                json={"audio_json": {**c_latest["audio_json"], "original_volume": 1.0, "fade_in_sec": 0.3, "fade_out_sec": 0.3}},
            )

            # Render final MP4
            ex = client.post(
                f"/api/clips/{cid}/export",
                json={"preset": "standard", "codec": "h264"},
            ).json()
            t_ex = _wait_task(client, ex["task"]["id"], timeout=180)
            assert t_ex["status"] == "completed", f"E2E export {idx} failed: {t_ex}"
            eid = ex["export"]["id"]
            created_export_ids.append(eid)

            ex_rec = client.get(f"/api/exports/{eid}").json()
            mp4 = Path(ex_rec["file_path"])
            assert mp4.exists()
            m = probe_video(mp4)
            assert (m["width"], m["height"]) == (1080, 1920)
            dl = client.get(f"/api/exports/{eid}/download")
            assert dl.status_code == 200 and len(dl.content) == mp4.stat().st_size

    # 2. Reopen project in a fresh TestClient session and assert full persistence
    with TestClient(app) as client2:
        p2 = client2.get(f"/api/projects/{project_id}").json()
        assert p2["status"] == "analyzed"
        assert p2["clip_count"] == 3
        assert p2["export_count"] == 3
        c0 = client2.get(f"/api/clips/{created_clip_ids[0]}").json()
        assert c0["facecam_crop_json"]["zoom"] == 1.1

        # 3. Security checks: path traversal blocked
        trav = client2.get("/api/media/file?path=../../backend/app/main.py")
        assert trav.status_code == 403

        # Cleanup E2E project
        client2.delete(f"/api/projects/{project_id}")


def test_milestone8_multiformat_ingest_and_cleanup():
    assert SHORT_SAMPLE.exists()
    settings = get_settings()

    with TestClient(app) as client:
        for ext in ("mov", "mkv", "webm"):
            out_fmt = settings.temp_dir / f"sample_test.{ext}"
            v_codec = "libvpx" if ext == "webm" else "libx264"
            a_codec = "libopus" if ext == "webm" else "aac"
            cmd = [
                settings.FFMPEG_BIN, "-y", "-ss", "0", "-t", "2.0",
                "-i", str(SHORT_SAMPLE), "-c:v", v_codec, "-c:a", a_codec, str(out_fmt)
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            assert proc.returncode == 0, f"Failed creating {ext}: {proc.stderr}"

            p = client.post("/api/projects", json={"name": f"Fmt_{ext}"}).json()
            pid = p["id"]
            try:
                with open(out_fmt, "rb") as f:
                    up = client.post(
                        f"/api/projects/{pid}/upload",
                        files={"file": (out_fmt.name, f, "application/octet-stream")},
                    )
                assert up.status_code == 200, f"Upload failed for {ext}: {up.text}"
                assert up.json()["duration_sec"] > 1.5
            finally:
                client.delete(f"/api/projects/{pid}")
                if out_fmt.exists():
                    out_fmt.unlink()

    # Verify cleanup_temp_files never touches source files outside temp_dir
    cleanup_temp_files(max_age_hours=9999)
    assert SHORT_SAMPLE.exists()
