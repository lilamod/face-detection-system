"""
Face Detection Video Streaming API
Entry point for the FastAPI application.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.routes import router
from app.core.config import settings
from app.db.database import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle: startup and shutdown."""
    logger.info("Starting Face Detection API...")
    await init_db()
    logger.info("Database initialized.")
    yield
    logger.info("Shutting down Face Detection API...")


app = FastAPI(
    title="Face Detection Video Streaming API",
    description=(
        "Real-time face detection with ROI storage and annotated video streaming. "
        "Accepts a video feed, detects faces using MediaPipe, stores ROI data in "
        "PostgreSQL, and streams annotated frames back to clients."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

app.include_router(router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
async def health_check():
    """Liveness probe – returns 200 when the service is up."""
    return {"status": "ok", "version": "1.0.0"}
