from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.routers import analysis, auth, billing, clips, exports, health, projects, settings as settings_router, tasks, templates, uploads, video
from app.routers.templates import seed_builtin_templates
from app.services.ai_analysis import run_analyze_project_task
from app.services.crop_tracker import run_track_crops_task
from app.services.render_engine import run_render_export_task
from app.services.url_importer import run_url_import_task
from app.services.video_engine import run_trim_task
from app.workers.dispatcher import register_task_handler
from app.workers.local_worker import local_worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


def register_all_workers() -> None:
    register_task_handler("import_url", run_url_import_task)
    register_task_handler("trim_video", run_trim_task)
    register_task_handler("analyze_video", run_analyze_project_task)
    register_task_handler("track_crops", run_track_crops_task)
    register_task_handler("render_export", run_render_export_task)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.ensure_storage_dirs()
    init_db()
    register_all_workers()
    local_worker.recover_stale_tasks()
    db = SessionLocal()
    try:
        seed_builtin_templates(db)
    finally:
        db.close()
    yield


app = FastAPI(title="ClipGenius AI API", version="1.0.0", lifespan=lifespan)

app_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origin_list,
    allow_origin_regex=r"^https://.*\.netlify\.app$|^https://.*\.vercel\.app$|^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(billing.router)

app.include_router(health.router)
app.include_router(projects.router)
app.include_router(uploads.router)
app.include_router(video.router)
app.include_router(analysis.router)
app.include_router(clips.router)
app.include_router(exports.router)
app.include_router(tasks.router)
app.include_router(templates.router)
app.include_router(settings_router.router)


@app.get("/")
def root():
    return {"app": "ClipGenius AI", "status": "ok"}
