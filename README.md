# ClipGenius AI

AI-powered viral video clipping, interactive crop editing, dynamic tracking, subtitle styling, and vertical 9:16 rendering platform.

## Quick Start (Windows)

### 1. Backend (FastAPI on port 8010)
```powershell
cd "d:\YouTube\AI\AI Video Clipper\clipgenius\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

### 2. Frontend (Next.js on port 3000)
```powershell
cd "d:\YouTube\AI\AI Video Clipper\clipgenius\frontend"
npm run dev
```

Or run `.\start_clipgenius.ps1` from `clipgenius/`.

## Optional External Infrastructure
- **PostgreSQL & Redis**: Run `docker compose up -d` and set `DATABASE_URL` and `WORKER_BACKEND=celery` + `REDIS_URL` in `.env`.
- **LLM Providers**: Set `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OLLAMA_HOST` in `.env` for LLM-augmented contextual scoring; otherwise ClipGenius AI uses its built-in multi-modal local scoring engine.
