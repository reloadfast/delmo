import importlib.metadata
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.connection import router as connection_router
from app.api.dashboard import router as dashboard_router
from app.api.logs import router as logs_router
from app.api.rules import router as rules_router
from app.api.scheduler import router as scheduler_router
from app.api.settings import router as settings_router
from app.api.torrents import router as torrents_router
from app.api.ws import router as ws_router
from app.core.database import init_db, seed_defaults
from app.services.scheduler import start_scheduler, stop_scheduler

logger = logging.getLogger(__name__)

# Built React SPA location — configurable via DELMO_FRONTEND_DIR env var
# (set in Docker image); falls back to the dev-tree relative path.
_frontend_env = os.environ.get("DELMO_FRONTEND_DIR", "")
_STATIC_DIR = (
    Path(_frontend_env)
    if _frontend_env
    else Path(__file__).parent.parent.parent / "frontend" / "dist"
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> Any:
    logger.info("Starting delmo…")
    await init_db()
    await seed_defaults()
    logger.info("Database ready.")
    start_scheduler()
    yield
    stop_scheduler()
    logger.info("Shutting down delmo.")


app = FastAPI(
    title="delmo",
    version=importlib.metadata.version("delmo"),
    description="Automatic torrent data mover via Deluge RPC",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # LAN-only; no auth layer required
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API routes ──────────────────────────────────────────────────────────────
app.include_router(settings_router, prefix="/api")
app.include_router(connection_router, prefix="/api")
app.include_router(torrents_router, prefix="/api")
app.include_router(rules_router, prefix="/api")
app.include_router(logs_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(ws_router, prefix="/api")
app.include_router(scheduler_router, prefix="/api")


@app.get("/api/health", tags=["meta"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


# ── Static SPA serving ──────────────────────────────────────────────────────
# Only mount when the frontend has been built (i.e. in Docker or after npm build)
if _STATIC_DIR.exists():
    _assets_dir = _STATIC_DIR / "assets"
    if _assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="assets")

    @app.get("/favicon.png", include_in_schema=False)
    @app.get("/favicon.ico", include_in_schema=False)
    @app.get("/apple-touch-icon.png", include_in_schema=False)
    @app.get("/icon.png", include_in_schema=False)
    async def serve_icon(request: Request) -> FileResponse:
        # Only these fixed public routes are mapped to disk.
        return FileResponse(_STATIC_DIR / request.url.path.removeprefix("/"))

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str) -> FileResponse:  # noqa: RUF029
        return FileResponse(_STATIC_DIR / "index.html")

else:

    @app.get("/{full_path:path}", include_in_schema=False)
    async def dev_placeholder(full_path: str) -> JSONResponse:  # noqa: RUF029
        return JSONResponse(
            {
                "message": "Frontend not built.",
                "hint": "cd frontend && npm run dev  (or docker compose up --build)",
            }
        )
