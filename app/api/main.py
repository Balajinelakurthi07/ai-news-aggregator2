"""
FastAPI application entry point.

This is equivalent to your Express server.js / index.js file.

Express:
    const express = require('express')
    const app = express()
    app.use('/api', subscribeRouter)
    app.listen(8000)

FastAPI:
    app = FastAPI()
    app.include_router(subscribe.router)
    # run with: uvicorn app.api.main:app --reload
"""
import logging
import sys
from pathlib import Path

# Ensure project root is importable when running directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import scheduler
from app.api.routes import subscribe, health, pipeline
from app.database.connection import engine, ensure_schema_updates
from app.database.models import Base

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Runs on startup / shutdown.
    Like Express's app.listen() callback but also handles cleanup.
    """
    # Create all DB tables (including subscribers) on startup
    logger.info("Creating database tables if they don't exist...")
    Base.metadata.create_all(bind=engine)
    ensure_schema_updates()
    logger.info("Database ready.")

    # Start background scheduler for automated daily runs
    scheduler.start_scheduler()

    yield  # app runs here

    logger.info("Shutting down...")
    scheduler.stop_scheduler()


# ── Create the app ──────────────────────────────────────────────────────────
app = FastAPI(
    title="AI News Aggregator API",
    description="Subscribe to receive a daily personalised AI news digest by email.",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS (needed when a frontend on a different port calls this API) ────────
# Like Express: app.use(cors())
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten this in production
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Register routers (like app.use() in Express) ────────────────────────────
app.include_router(health.router)
app.include_router(subscribe.router)
app.include_router(pipeline.router)

# Mount static files if directory exists
if (FRONTEND_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR / "static")), name="static")


@app.get("/")
def root():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {
        "service": "AI News Aggregator",
        "docs": "/docs",
        "health": "/health",
    }

