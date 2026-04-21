"""
VoicePay — FastAPI Server Entry Point
======================================
Starts the server, registers routers, configures CORS and middleware.

Run:   uvicorn main:app --reload --port 8000
Docs:  http://localhost:8000/docs
"""

import os
import time
import logging
import threading
import tempfile
import wave
import struct
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from routers import auth, enroll, payment, transaction
from blockchain.blockchain import get_blockchain
from services.session_store import session_store
from services.auth_store import auth_store
from services.speech_command import transcribe_command


# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("voicepay")


# ── Whisper Warmup ─────────────────────────────────────────────────────────────
def _warmup_whisper():
    """Load Whisper model in background at startup so first request is fast."""
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp_path = Path(f.name)

        with wave.open(str(tmp_path), 'w') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(struct.pack('<' + 'h' * 16000, *([0] * 16000)))

        transcribe_command(tmp_path, language="en")
        tmp_path.unlink(missing_ok=True)
        logger.info("Whisper model warmed up and ready.")
    except Exception as e:
        logger.warning(f"Whisper warmup failed (non-fatal): {e}")


# ── Startup / Shutdown ─────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once on startup and once on shutdown."""
    logger.info("VoicePay server starting…")

    # Ensure required directories exist
    for directory in ["data", "enrolled_voices", "logs", "temp_audio"]:
        os.makedirs(directory, exist_ok=True)
        logger.info(f"  ✓  directory ready: {directory}/")

    # Load persistent blockchain state and validate it once on boot.
    chain = get_blockchain()
    logger.info("  ✓  blockchain ready (valid=%s, blocks=%d)", chain.is_chain_valid(), len(chain.chain))

    # Warm up Whisper in background so first /pay/dialog is fast
    threading.Thread(target=_warmup_whisper, daemon=True).start()
    logger.info("  ✓  Whisper warmup started in background")

    logger.info("VoicePay server ready  →  http://localhost:8000/docs")

    yield  # server runs here

    # Shutdown
    logger.info("VoicePay server shutting down…")
    session_store.clear_all()
    auth_store.clear_all()
    logger.info("  ✓  sessions cleared")


# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="VoicePay API",
    description=(
        "Multilingual voice payment system with blockchain settlement.\n\n"
        "**Payment flow:**\n"
        "1. `POST /api/v1/enroll` — register voice\n"
        "2. `POST /api/v1/pay/start` — authenticate + parse command\n"
        "3. `POST /api/v1/pay/confirm` — phrase OTP + execute payment\n\n"
        "All audio endpoints accept `multipart/form-data` with a `.wav` file."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


# ── CORS ───────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request timing middleware ──────────────────────────────────────────────────
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
    logger.info(
        f"{request.method:6s} {request.url.path:<30s} "
        f"→ {response.status_code}  ({elapsed_ms}ms)"
    )
    return response


# ── Global error handler ───────────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "Something went wrong. Please try again.",
        },
    )


# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(auth.router,        prefix="/api/v1", tags=["Auth"])
app.include_router(enroll.router,      prefix="/api/v1", tags=["Enrollment"])
app.include_router(payment.router,    prefix="/api/v1", tags=["Payment"])
app.include_router(transaction.router, prefix="/api/v1", tags=["Transaction"])


# ── Health ─────────────────────────────────────────────────────────────────────
@app.get("/health", tags=["System"], summary="Health check")
def health_check():
    """Returns 200 if running. Use in Docker HEALTHCHECK."""
    return {
        "status": "ok",
        "version": "1.0.0",
        "active_sessions": session_store.count(),
    }


@app.get("/", tags=["System"], summary="API info", include_in_schema=False)
def root():
    return {
        "name": "VoicePay API",
        "docs": "/docs",
        "health": "/health",
    }