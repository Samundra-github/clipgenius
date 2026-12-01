# ClipGenius AI

AI-powered viral video clipping, interactive dual-region crop editing, dynamic crop tracking, animated subtitle styling, and vertical 9:16 rendering platform.

## Key Features
- **Large File & URL Ingest**: 64 MB parallel chunked uploader (up to 100 GB default, configurable unlimited with `MAX_UPLOAD_MB=0`) for MP4, MOV, MKV, WebM, plus authorized URL import (`yt-dlp`) with quality selection (`720p Fast`, `1080p HD`, `Best`).
- **Fast AI Viral Moment Detection**: Full-stream audio RMS + rolling z-score spike detection, single-pass FFmpeg keyframe visual scan, targeted `openai-whisper` word-level transcription, and 7-dimension contextual scoring (local multi-modal engine or optional OpenAI/Gemini/Anthropic/Ollama).
- **Interactive Crop & Layout Editor**: 8 composition layouts (`Facecam Top / Gameplay Bottom`, `Gameplay Top / Facecam Bottom`, side-by-side, fullscreen, PiP overlay, custom), OpenCV facecam/gameplay region suggestions, independent draggable/resizable boxes, and 3 synchronized live previews.
- **Dynamic Tracking & Multi-Track Timeline**: Facecam/gameplay drift warnings, keyframe interpolation (`linear`/`hold`), frame stepping, trim/split, duration presets, Undo/Redo, and autosave.
- **AI Subtitles & Audio Mixer**: Word-level captions with 6 presets (`gaming`, `bold_viral`, `minimal`, `podcast`, `word_by_word`, `custom`), inline text editing synced to word timestamps, `.ass` burn-in, volume/mute/fades, noise reduction (`afftdn`), and optional background music mixing.
- **FFmpeg Export Engine**: `Standard`, `High Quality`, `Ultra`, and `Custom` presets in H.264/H.265 MP4 with hardware encoder auto-detection (`nvenc`, `qsv`, `amf`, `mf`) and safe fallback to `libx264`/`libx265`.

## Tech Stack
- **Frontend**: Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS
- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2.0 (SQLite WAL default or PostgreSQL)
- **Media & AI**: FFmpeg / FFprobe, OpenCV, PySceneDetect, OpenAI Whisper, yt-dlp

## Prerequisites
- Python 3.11+
- Node.js 18+ & npm
- `ffmpeg` and `ffprobe` on `PATH`

## Setup & Run

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8010
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```

Open **`http://127.0.0.1:3000`** in your browser. (On Windows, you can also run `.\start_clipgenius.ps1` from the repo root.)

## Optional External Infrastructure
- **PostgreSQL & Redis**: Copy `.env.example` to `.env`, run `docker compose up -d`, and set `DATABASE_URL` and `WORKER_BACKEND=celery` + `REDIS_URL`.
- **LLM Providers**: Set `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OLLAMA_HOST` in `.env` for LLM-augmented contextual scoring.

## Documentation
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DEVELOPMENT.md](DEVELOPMENT.md)
- [TESTING.md](TESTING.md)
