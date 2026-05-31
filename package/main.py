#!/usr/bin/env python3
"""
Unified local entrypoint:
- Starts FastAPI backend
- Serves built frontend static assets from ./static
- Uses .env and ai_polish.db in the package directory
"""

import os
import re
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from version_metadata import LOCAL_APP_VERSION

# Avoid GBK console encode crashes on symbols printed by legacy modules.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR / "backend"
STATIC_DIR = APP_DIR / "static"
ENV_FILE = APP_DIR / ".env"
DB_FILE = APP_DIR / "ai_polish.db"
REPORT_PROCESS_PARALLELISM = 5

os.chdir(APP_DIR)

if ENV_FILE.exists():
    load_dotenv(ENV_FILE)

os.environ.setdefault("DATABASE_URL", f"sqlite:///{DB_FILE}")

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.database import SessionLocal, init_db
from app.models.models import CustomPrompt
from app.routes import admin, optimization, prompts
from app.services.ai_service import get_default_enhance_prompt, get_default_polish_prompt
from app.word_formatter import router as word_formatter_router
from app.word_formatter.services import get_job_manager


app = FastAPI(
    title="AI Writing Assistant",
    description="Local integrated app",
    version=LOCAL_APP_VERSION,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_no_cache_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


app.include_router(admin.router, prefix="/api")
app.include_router(prompts.router, prefix="/api")
app.include_router(optimization.router, prefix="/api")
app.include_router(word_formatter_router, prefix="/api")


@app.on_event("startup")
async def startup_event():
    print(f"\n[INFO] App dir: {APP_DIR}")
    print(f"[INFO] Env file: {ENV_FILE}")
    print(f"[INFO] Database: {DB_FILE}")
    print(f"[INFO] Static dir: {STATIC_DIR}")

    init_db()

    db = SessionLocal()
    try:
        polish_prompt = db.query(CustomPrompt).filter(
            CustomPrompt.is_system.is_(True),
            CustomPrompt.stage == "polish",
        ).first()
        if not polish_prompt:
            db.add(
                CustomPrompt(
                    name="Default Polish Prompt",
                    stage="polish",
                    content=get_default_polish_prompt(),
                    is_default=True,
                    is_system=True,
                )
            )

        enhance_prompt = db.query(CustomPrompt).filter(
            CustomPrompt.is_system.is_(True),
            CustomPrompt.stage == "enhance",
        ).first()
        if not enhance_prompt:
            db.add(
                CustomPrompt(
                    name="Default Enhance Prompt",
                    stage="enhance",
                    content=get_default_enhance_prompt(),
                    is_default=True,
                    is_system=True,
                )
            )

        db.commit()
    finally:
        db.close()


@app.on_event("shutdown")
async def shutdown_event():
    await get_job_manager().shutdown()


@app.get("/health")
async def health_check():
    return JSONResponse(
        content={
            "status": "healthy",
            "version": LOCAL_APP_VERSION,
            "report_process_parallelism": REPORT_PROCESS_PARALLELISM,
        },
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


def _check_url_format(base_url: Optional[str]) -> tuple[bool, Optional[str]]:
    if not base_url or not base_url.strip():
        return False, "Base URL is not configured"
    if not re.match(r"^https?://[^\s/$.?#].[^\s]*$", base_url, re.IGNORECASE):
        return False, "Base URL format is invalid"
    return True, None


async def _check_model_health(model: str, base_url: Optional[str]) -> dict:
    if not model or not model.strip():
        return {"status": "unavailable", "model": model, "base_url": base_url, "error": "Model not configured"}

    is_valid, error_msg = _check_url_format(base_url)
    if not is_valid:
        return {"status": "unavailable", "model": model, "base_url": base_url, "error": error_msg}

    return {"status": "available", "model": model, "base_url": base_url}


@app.get("/api/health/models")
async def check_models_health():
    results = {"overall_status": "healthy", "models": {}}

    results["models"]["polish"] = await _check_model_health(settings.POLISH_MODEL, settings.POLISH_BASE_URL)
    results["models"]["enhance"] = await _check_model_health(settings.ENHANCE_MODEL, settings.ENHANCE_BASE_URL)

    if getattr(settings, "EMOTION_MODEL", None):
        results["models"]["emotion"] = await _check_model_health(settings.EMOTION_MODEL, settings.EMOTION_BASE_URL)

    if any(m["status"] == "unavailable" for m in results["models"].values()):
        results["overall_status"] = "degraded"

    return JSONResponse(
        content=results,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


if STATIC_DIR.exists():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    def _index_or_404():
        index_file = STATIC_DIR / "index.html"
        if index_file.exists():
            return FileResponse(
                str(index_file),
                headers={
                    "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                    "Pragma": "no-cache",
                    "Expires": "0",
                },
            )
        raise HTTPException(status_code=404, detail="Frontend index.html not found")

    @app.get("/")
    async def serve_root():
        return _index_or_404()

    @app.get("/admin")
    @app.get("/admin/{path:path}")
    async def serve_admin(path: str = ""):
        return _index_or_404()

    @app.get("/workspace")
    @app.get("/workspace/{path:path}")
    async def serve_workspace(path: str = ""):
        return _index_or_404()

    @app.get("/word-formatter")
    @app.get("/word-formatter/{path:path}")
    async def serve_word_formatter(path: str = ""):
        return _index_or_404()

    @app.get("/session/{session_id}")
    async def serve_session(session_id: str):
        return _index_or_404()

    @app.get("/access/{card_key}")
    async def serve_access(card_key: str):
        return _index_or_404()

    @app.get("/{file_path:path}")
    async def serve_static(file_path: str):
        if file_path.startswith("api/") or file_path.startswith("docs") or file_path.startswith("openapi"):
            raise HTTPException(status_code=404, detail="Not found")

        full_path = STATIC_DIR / file_path
        if full_path.exists() and full_path.is_file():
            return FileResponse(str(full_path))

        return _index_or_404()
else:

    @app.get("/")
    async def root_without_static():
        return {
            "message": "API is running",
            "version": LOCAL_APP_VERSION,
            "report_process_parallelism": REPORT_PROCESS_PARALLELISM,
            "docs": "/docs",
            "note": "static directory not found; only API endpoints are available",
        }


def open_browser(port: int):
    time.sleep(2)
    url = f"http://localhost:{port}"
    print(f"[INFO] Opening browser: {url}")
    try:
        webbrowser.open(url)
    except Exception as e:
        print(f"[WARN] Failed to open browser: {e}")


def create_sample_env():
    if ENV_FILE.exists():
        return

    content = """# Local config
SERVER_HOST=0.0.0.0
SERVER_PORT=9800

# API keys and model settings
OPENAI_API_KEY=your-api-key
OPENAI_BASE_URL=https://api.openai.com/v1
POLISH_MODEL=gpt-5
POLISH_API_KEY=your-api-key
POLISH_BASE_URL=https://api.openai.com/v1
ENHANCE_MODEL=gpt-5
ENHANCE_API_KEY=your-api-key
ENHANCE_BASE_URL=https://api.openai.com/v1

# Security
SECRET_KEY=please-change-this-to-a-random-string
ADMIN_USERNAME=admin
ADMIN_PASSWORD=please-change-this-password

# Local no-login mode
DISABLE_AUTH=true
LOCAL_BYPASS_CARD_KEY=LOCAL-ACCESS
"""
    ENV_FILE.write_text(content, encoding="utf-8")
    print(f"[INFO] Created sample env file: {ENV_FILE}")


def main():
    create_sample_env()

    host = settings.SERVER_HOST
    port = settings.SERVER_PORT
    if settings.DISABLE_AUTH and host == "0.0.0.0":
        # In no-login mode, keep the service local-only by default.
        host = "127.0.0.1"
        print("[WARN] DISABLE_AUTH=true, force binding to 127.0.0.1 for local safety")

    print("\n" + "=" * 60)
    print("AIGC-Polish-Assistant - 启动中...")
    print("=" * 60)
    print(f"\n[INFO] 服务地址: http://{host}:{port}")
    print(f"[INFO] 管理后台: http://{host}:{port}/admin")
    print(f"[INFO] API 文档: http://{host}:{port}/docs")
    print("\nPress Ctrl+C to stop")
    print("=" * 60 + "\n")

    if os.getenv("NO_BROWSER", "0") != "1":
        t = threading.Thread(target=open_browser, args=(port,), daemon=True)
        t.start()

    try:
        uvicorn.run(app, host=host, port=port, log_level="info", access_log=True)
    except KeyboardInterrupt:
        print("\n\nService stopped")


if __name__ == "__main__":
    main()
