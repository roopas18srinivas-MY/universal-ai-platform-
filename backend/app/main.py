"""
Universal AI Knowledge & Intelligence Platform - Backend entry point.

This file creates the FastAPI application, configures CORS so the
frontend can talk to it, registers all feature routers, and defines
the root and health endpoints. Configurable values come from
app/core/config.py.
"""
import io
from pathlib import Path
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from gtts import gTTS
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

# The central settings object (validated when this import runs)
from app.core.config import settings
from app.core.logging_config import configure_logging
from app.database.init_db import check_database, missing_tables
from app.database.session import engine
from starlette.concurrency import run_in_threadpool

# Import the router file for each feature (each file contains a "router" object)
from app.api import (
    analysis,
    auth,
    campus,
    chatbot,
    documents,
    knowledge_graph,
    profile,
    progress,
    video,
    voice,
)

# Logging is set up from settings before anything else logs a message.
configure_logging()
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1. Startup / shutdown
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once when the server starts, and once when it stops."""
    settings.ensure_directories()
    logger.info(
        "Starting %s v%s (environment=%s, debug=%s)",
        settings.app_name,
        settings.app_version,
        settings.environment,
        settings.debug,
    )
    for warning in settings.get_warnings():
        logger.warning(warning)
    if check_database():
        logger.info("Database connection OK")
        missing = missing_tables()
        if missing:
            logger.warning(
                "Database tables missing: %s. Run: alembic upgrade head",
                ", ".join(missing),
            )
    else:
        logger.error("Database connection FAILED. Check DATABASE_URL in .env.")
    yield
    engine.dispose()
    logger.info("Shutting down %s", settings.app_name)


# ---------------------------------------------------------------------------
# 2. Create the FastAPI application
# ---------------------------------------------------------------------------
app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
    docs_url="/docs" if settings.enable_docs else None,
    redoc_url="/redoc" if settings.enable_docs else None,
    openapi_url="/openapi.json" if settings.enable_docs else None,
)

# ---------------------------------------------------------------------------
# 3. Configure CORS
# ---------------------------------------------------------------------------
# The list of allowed frontend addresses comes from settings
# (CORS_ORIGINS in .env, or the default list in config.py).
origins = settings.cors_origins_list

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],   # GET, POST, PUT, DELETE, etc.
    allow_headers=["*"],   # Any request headers
)


# ---------------------------------------------------------------------------
# 4. Error handlers
# ---------------------------------------------------------------------------

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Handles known errors such as 404 Not Found or 405 Method Not Allowed."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "error": exc.detail},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handles invalid request data (wrong types, missing fields, etc.)."""
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": "Invalid request data.",
            "details": jsonable_encoder(exc.errors()),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Catches any unexpected error so the server never returns a raw crash page."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"success": False, "error": "Internal server error."},
    )


# ---------------------------------------------------------------------------
# 5. Register routers
# ---------------------------------------------------------------------------
app.include_router(auth.router)
app.include_router(chatbot.router)
app.include_router(documents.router)
app.include_router(knowledge_graph.router)
app.include_router(analysis.router)
app.include_router(campus.router)
app.include_router(profile.router)
app.include_router(progress.router)
app.include_router(video.router)
app.include_router(voice.router)


# ---------------------------------------------------------------------------
# 6. Core endpoints
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    """Welcome message - open http://127.0.0.1:8000/ to see it."""
    return {
        "message": f"Welcome to the {settings.app_name} API!",
        "docs": "/docs" if settings.enable_docs else None,
        "health": f"{settings.api_prefix}/health",
    }


@app.get(f"{settings.api_prefix}/health")
async def health_check():
    """Health check - lets the frontend (or you) confirm the backend is running."""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "connected" if await run_in_threadpool(check_database) else "unavailable",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
class TTSRequest(BaseModel):
    text: str
    lang: str


@app.post("/api/tts")
def text_to_speech(req: TTSRequest):
    """Turns text into speech audio for languages the browser has no voice for."""
    if req.lang not in {"en", "hi", "kn", "ta", "te"}:
        raise HTTPException(status_code=400, detail="Unsupported language")
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="No text")
    buffer = io.BytesIO()
    gTTS(text=req.text[:3000], lang=req.lang).write_to_fp(buffer)
    return Response(content=buffer.getvalue(), media_type="audio/mpeg")

# ---------------------------------------------------------------------------
# 7. Optional: start the server with `python -m app.main` (run from backend/)
#    Host, port and auto-reload come from settings.
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.backend_host,
        port=settings.backend_port,
        reload=settings.backend_reload,
    )
    from pathlib import Path
from fastapi.staticfiles import StaticFiles
app.mount("/frontend", StaticFiles(directory=Path(__file__).resolve().parents[2] / "frontend", html=True), name="frontend")