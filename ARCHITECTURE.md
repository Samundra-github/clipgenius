# ClipGenius AI — Architecture

## Overview
ClipGenius AI is a modular full-stack AI video clipping, interactive cropping, and vertical rendering platform designed for gaming livestreams, podcasts, reactions, and long-form content.

## Directory Structure
- `backend/app/config.py`: Pydantic settings driven by `.env` (no hardcoded secrets).
- `backend/app/database.py`: SQLAlchemy 2.0 engine supporting PostgreSQL (`DATABASE_URL`) and local SQLite (WAL mode).
- `backend/app/models/entities.py`: Relational schema (`Project`, `TranscriptSegment`, `Highlight`, `ClipProject`, `ExportRecord`, `BackgroundTask`, `TemplateRecord`, `AppSetting`).
- `backend/app/services/`: Core domain services (media probing, video engine, AI analysis, CV region detection, composition engine, dynamic crop tracking, subtitles, audio mixing, FFmpeg export rendering).
- `backend/app/workers/`: Background task system supporting local ThreadPool (`local_worker.py`) and Redis/Celery (`celery_app.py`).
- `backend/app/routers/`: REST API endpoints.
- `frontend/src/`: Next.js 14 (App Router, TypeScript, Tailwind CSS) dark SaaS studio UI.
- `storage/`: Local media storage (`uploads/`, `frames/`, `audio/`, `exports/`, `music/`, `temp/`).

## Preview-to-FFmpeg Parity
All crop rectangles are stored in normalized `[0.0, 1.0]` source coordinates (`x, y, w, h, zoom, pan_x, pan_y`). Both `frontend/src/lib/layoutMath.ts` and `backend/app/services/composition_engine.py` execute identical aspect-preserving geometry calculations for all 8 layouts (`facecam_top_gameplay_bottom`, `gameplay_top_facecam_bottom`, `facecam_left_gameplay_right`, `gameplay_left_facecam_right`, `fullscreen_gameplay`, `fullscreen_facecam`, `facecam_overlay_gameplay`, `custom`).
