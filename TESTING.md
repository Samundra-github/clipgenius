# ClipGenius AI — Testing Documentation

## Running Backend Tests
```powershell
cd "d:\YouTube\AI\AI Video Clipper\clipgenius\backend"
.\.venv\Scripts\python.exe -m pytest tests -v
```

## Running Frontend Build Verification
```powershell
cd "d:\YouTube\AI\AI Video Clipper\clipgenius\frontend"
npm run build
```

## Milestone Test Suites & Verified Results
- `tests/test_milestone1.py` + `tests/test_milestone2.py`: **PASSED (2/2 in 25.54s)** — Health, project CRUD, chunked upload, FFprobe metadata, HTTP Range `206` streaming, URL validation, frame extraction, filmstrip, waveform peaks, background trim + A/V sync, task retry.
- `tests/test_milestone3.py`: **PASSED (1/1 in 208.40s)** — Real 30-minute (1800s) livestream Whisper transcription, scene detection, audio/visual scoring, >=3 AI highlights, thumbnails, sorting, manual highlights.
- `tests/test_milestone4.py` + `tests/test_milestone5.py` + `tests/test_milestone6.py` + `tests/test_milestone7.py`: **PASSED (4/4 in 39.98s)** — CV detection, all 8 layouts via FFmpeg, pixel-level crop verification, moving-facecam tracking warning & keyframe interpolation, word-level subtitles across all 6 presets & trim resync, audio effects & music mixing, 1080×1920 MP4 renders & downloads.
- `tests/test_milestone8_e2e.py`: **PASSED (2/2 in 225.35s)** — Full 23-point 30-minute livestream workflow, fresh DB reopen persistence, MP4/MOV/MKV/WebM multi-format ingest, path traversal security, and temp cleanup.
- `frontend` `npm run build`: **PASSED** — All 11 Next.js 14 App Router routes compiled and type-checked.
