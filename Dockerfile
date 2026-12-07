# Full-stack ClipGenius AI container (Next.js frontend + FastAPI/FFmpeg backend)
FROM node:18-slim AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
# Same-origin proxy via next.config.mjs INTERNAL_API_URL=http://127.0.0.1:8010
ENV INTERNAL_API_URL=http://127.0.0.1:8010
RUN npm run build

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=3000 \
    INTERNAL_API_URL=http://127.0.0.1:8010

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    curl \
    nodejs \
    npm \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY --from=frontend-builder /app/frontend ./frontend/

RUN mkdir -p /app/backend/storage/uploads \
    /app/backend/storage/chunks \
    /app/backend/storage/proxies \
    /app/backend/storage/thumbnails \
    /app/backend/storage/exports \
    /app/backend/storage/audio \
    /app/backend/storage/frames

EXPOSE 3000

CMD ["sh", "-c", "uvicorn app.main:app --app-dir /app/backend --host 127.0.0.1 --port 8010 & cd /app/frontend && npx next start -H 0.0.0.0 -p ${PORT:-3000}"]
