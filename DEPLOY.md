# Deploying ClipGenius AI

ClipGenius AI is a monorepo with:
- `frontend/` — Next.js 14 App Router web UI
- `backend/` — FastAPI + FFmpeg + Faster-Whisper + yt-dlp video processing API
- `mobile/` — Flutter Android app (`ClipGenius AI v2.0.0`)

Because Next.js is inside `frontend/` (not the repository root), root-level deployment configs (`vercel.json`, `netlify.toml`, `Dockerfile`, `render.yaml`) are included so platforms serve the website automatically.

---

## Option 1: Single-Container Full-Stack Deploy (Render / Railway / Fly.io / Docker)

Runs **both** the Next.js website (port `3000`) and the FastAPI/FFmpeg backend (port `8010`) in one container, with `/api/*` automatically proxied to the backend.

1. Connect `https://github.com/Samundra-github/clipgenius` to **Render** (uses `render.yaml` automatically) or **Railway** / **Docker**.
2. Or run locally with Docker:
   ```bash
   docker build -t clipgenius-ai .
   docker run -p 3000:3000 clipgenius-ai
   ```
3. Open `http://localhost:3000` (website + API ready immediately).

---

## Option 2: Split Deploy (Vercel / Netlify Frontend + Backend Server)

### 1. Deploy the Backend (`backend/Dockerfile`)
Deploy `backend/` on **Render**, **Railway**, **Fly.io**, or a GPU/CPU VPS:
- **Build**: Docker (`backend/Dockerfile`) or `pip install -r backend/requirements.txt` (requires `ffmpeg` installed)
- **Start**: `uvicorn app.main:app --host 0.0.0.0 --port 8010`
- **Optional Env Vars**: `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `WHISPER_MODEL=tiny`

### 2. Deploy the Frontend (Vercel or Netlify)
`vercel.json` and `netlify.toml` at the repo root already point to `frontend/`.
Set one of these environment variables on Vercel/Netlify:
- `INTERNAL_API_URL=https://your-backend-domain.com` (recommended — proxies `/api/*` through Next.js rewrites)
- OR `NEXT_PUBLIC_API_URL=https://your-backend-domain.com`

You can also change the backend URL live at any time from the **Settings** page in the web UI or mobile app.

---

## Option 3: Android APK (`mobile/`)

Build the release APK locally:
```bash
cd mobile
flutter pub get
flutter build apk --release
```
Then open **Settings** in the app and set your Backend Server URL (for local Wi-Fi testing, use `http://<YOUR_PC_LAN_IP>:8010`; for Android Emulator, `http://10.0.2.2:8010`; for cloud deploy, `https://your-backend-domain.com`).
