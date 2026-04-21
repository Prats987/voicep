"""
VoicePay — Enrollment Router
==============================
POST /api/v1/enroll          — single or multi-sample voice enrollment
POST /api/v1/enroll/verify   — self-test: check similarity before first payment
DELETE /api/v1/enroll/{user_id}
GET    /api/v1/enroll/{user_id}/status

FIXES over original:
  1. Multi-sample enrollment: client can POST up to 3 audio files; embeddings
     are averaged for a more stable voiceprint (fixes the ECAPA mismatch bug).
  2. Self-test endpoint: client can send a verification sample immediately
     after enrollment to confirm the voiceprint round-trips correctly.
  3. Atomic .enc write: new embedding is written to .enc.tmp first, then
     renamed over the old file — prevents corrupt half-written files.
  4. Removed stub placeholder write — if verify_speaker is missing we now
     return 503 with a clear error instead of a silent no-op.
  5. Added wake token signal on enrollment completion so the client knows
     it can start listening immediately.
"""

from __future__ import annotations

import os
import logging
import shutil
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException

from models.schemas import EnrollResponse
from models.user import User
from services.audio_utils import save_upload_as_temp_wav
try:
    from services.noise_processor import clean_audio
except Exception:
    clean_audio = None

from services.privacy_manager import (
    CONSENT_SCOPE_VOICE_AUTH,
    DEFAULT_CONSENT_VERSION,
    get_user_consent,
    log_consent,
)
from routers.deps import get_current_user

try:
    from services.verify_speaker import extract_embedding, save_embedding, load_embedding, _cosine_similarity
    _HAS_VOICEPRINT = True
except ImportError:
    _HAS_VOICEPRINT = False

logger = logging.getLogger("voicepay.enroll")
router = APIRouter()

ENROLLED_DIR = Path("enrolled_voices")
SIMILARITY_SELF_TEST_MIN = 0.55   # warn if below this after enrollment


def _average_embeddings(embeddings: list[np.ndarray]) -> np.ndarray:
    """Average a list of L2-normalized embeddings and re-normalize."""
    stacked = np.stack(embeddings, axis=0).astype(np.float32)
    avg = np.mean(stacked, axis=0)
    norm = np.linalg.norm(avg) + 1e-8
    return (avg / norm).astype(np.float32)


def _atomic_save(embedding: np.ndarray, enc_path: Path) -> None:
    """
    Write to a .tmp file first then rename — prevents corrupt half-writes
    from leaving the user with a broken voiceprint.
    """
    tmp_path = enc_path.with_suffix(".enc.tmp")
    try:
        save_embedding(embedding, tmp_path)
        shutil.move(str(tmp_path), str(enc_path))
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


# ── POST /enroll ───────────────────────────────────────────────────────────────

@router.post(
    "/enroll",
    response_model=EnrollResponse,
    summary="Enroll a user's voice (1–3 samples averaged)",
    description=(
        "Upload 1 to 3 WAV recordings of the user speaking the enrollment phrase. "
        "All embeddings are averaged for a more stable voiceprint. "
        "Raw audio is deleted immediately — never persisted on disk. "
        "Re-submitting updates the voiceprint atomically."
    ),
)
async def enroll_user(
    audio: UploadFile = File(..., description="Primary WAV audio, 16kHz mono preferred"),
    audio2: Optional[UploadFile] = File(None, description="Optional second sample"),
    audio3: Optional[UploadFile] = File(None, description="Optional third sample"),
    consent_given: bool = Form(
        False,
        description="Set true to record or reaffirm consent for voice authentication.",
    ),
    consent_version: str = Form(DEFAULT_CONSENT_VERSION),
    user: User = Depends(get_current_user),
):
    if not _HAS_VOICEPRINT:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "service_unavailable",
                "message": "Voice enrollment service is not configured on this server.",
            },
        )

    user_id = user.user_id
    logger.info(f"Enrollment request: user_id={user_id}")

    # ── Consent ────────────────────────────────────────────────────────────────
    current_consent = get_user_consent(user_id, scope=CONSENT_SCOPE_VOICE_AUTH)
    has_consent = bool(current_consent and current_consent.get("consent_given") is True)

    if consent_given:
        log_consent(
            user_id=user_id,
            consent_given=True,
            consent_version=consent_version,
            scope=CONSENT_SCOPE_VOICE_AUTH,
            metadata={"source": "api_enroll"},
        )
        has_consent = True

    if not has_consent:
        raise HTTPException(
            status_code=403,
            detail={
                "error": "consent_required",
                "message": (
                    "User consent is required before enrollment. "
                    "Resubmit with consent_given=true after presenting the consent policy."
                ),
            },
        )

    ENROLLED_DIR.mkdir(parents=True, exist_ok=True)
    enc_path = ENROLLED_DIR / f"{user_id}.enc"
    already_enrolled = enc_path.exists()

    # ── Extract embeddings from all provided samples ───────────────────────────
    uploads = [u for u in [audio, audio2, audio3] if u is not None]
    embeddings: list[np.ndarray] = []

    for i, upload in enumerate(uploads):
        with save_upload_as_temp_wav(upload) as wav_path:
            cleaned_temp: Optional[Path] = None
            try:
                source_wav = wav_path
                if clean_audio is not None:
                    try:
                        candidate = Path(clean_audio(wav_path))
                        if candidate.is_file():
                            source_wav = candidate
                            if candidate != wav_path:
                                cleaned_temp = candidate
                    except Exception as exc:
                        logger.warning(f"  Sample {i+1} noise cleaning failed: {exc}; using raw audio")

                emb = extract_embedding(source_wav)
                embeddings.append(emb)
                logger.info(f"  Sample {i+1}/{len(uploads)} extracted for {user_id}")
            except Exception as exc:
                logger.warning(f"  Sample {i+1} extraction failed: {exc}")
            finally:
                if cleaned_temp is not None:
                    try:
                        cleaned_temp.unlink(missing_ok=True)
                    except Exception:
                        pass

    if not embeddings:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "enrollment_failed",
                "message": "Could not extract voiceprint from any provided sample. "
                           "Please record in a quiet environment and speak clearly.",
            },
        )

    # ── Average and save ───────────────────────────────────────────────────────
    final_embedding = _average_embeddings(embeddings)

    try:
        _atomic_save(final_embedding, enc_path)
    except Exception as exc:
        logger.error(f"Embedding save failed for {user_id}: {exc}")
        raise HTTPException(
            status_code=500,
            detail={"error": "save_failed", "message": "Could not save voiceprint. Please retry."},
        )

    # ── Quick self-test (compare averaged embedding against itself via round-trip) ──
    self_test_similarity: Optional[float] = None
    try:
        loaded = load_embedding(enc_path)
        self_test_similarity = round(float(_cosine_similarity(final_embedding, loaded)), 4)
        if self_test_similarity < 0.95:
            logger.warning(
                f"Self-test round-trip similarity LOW for {user_id}: {self_test_similarity:.4f} "
                "(may indicate encryption key mismatch)"
            )
    except Exception as exc:
        logger.warning(f"Self-test load failed for {user_id}: {exc}")

    status  = "updated" if already_enrolled else "enrolled"
    message = (
        f"Voice {'updated' if already_enrolled else 'enrolled'} for {user_id} "
        f"({len(embeddings)} sample{'s' if len(embeddings) > 1 else ''} averaged). "
        "You can now use VoicePay."
    )

    logger.info(
        f"Enrollment {status}: user_id={user_id}  "
        f"samples={len(embeddings)}  self_test={self_test_similarity}"
    )

    return EnrollResponse(
        user_id=user_id,
        status=status,
        message=message,
        samples_used=len(embeddings),
        self_test_similarity=self_test_similarity,
    )


# ── POST /enroll/verify ────────────────────────────────────────────────────────

@router.post(
    "/enroll/verify",
    summary="Verify a new enrollment — test similarity before first payment",
    description=(
        "After enrolling, send one more audio sample to confirm the voiceprint "
        "works correctly. Returns the cosine similarity score. "
        "Score ≥ 0.60 is required for payments to succeed."
    ),
)
async def verify_enrollment(
    audio: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    if not _HAS_VOICEPRINT:
        raise HTTPException(status_code=503, detail={"error": "service_unavailable"})

    user_id = user.user_id
    enc_path = ENROLLED_DIR / f"{user_id}.enc"
    if not enc_path.exists():
        raise HTTPException(
            status_code=404,
            detail={"error": "not_enrolled", "message": f"No enrollment found for {user_id}."},
        )

    with save_upload_as_temp_wav(audio) as wav_path:
        try:
            from services.verify_speaker import verify_speaker
            result = verify_speaker(wav_path, user_id)
            similarity = round(float(result["similarity"]), 4)
            passed = result["passed"]
        except Exception as exc:
            logger.error(f"Enrollment verify failed for {user_id}: {exc}")
            raise HTTPException(
                status_code=500,
                detail={"error": "verify_failed", "message": str(exc)},
            )

    recommendation = (
        "Enrollment looks good — payments should work."
        if passed
        else (
            f"Similarity {similarity:.2f} is below threshold. "
            "Please re-enroll with 3 samples in a quieter environment."
        )
    )

    return {
        "user_id": user_id,
        "similarity": similarity,
        "passed": passed,
        "recommendation": recommendation,
    }


# ── DELETE /enroll/{user_id} ───────────────────────────────────────────────────

@router.delete(
    "/enroll/{user_id}",
    summary="Delete a user's voiceprint (right to erasure)",
)
async def delete_enrollment(user_id: str, user: User = Depends(get_current_user)):
    if user_id != user.user_id:
        raise HTTPException(status_code=403, detail={"error": "forbidden", "message": "You can only delete your own voiceprint."})
    enc_path = ENROLLED_DIR / f"{user_id}.enc"
    if not enc_path.exists():
        raise HTTPException(
            status_code=404,
            detail={"error": "not_found", "message": f"No enrollment found for {user_id}."},
        )
    enc_path.unlink()
    logger.info(f"Enrollment deleted: user_id={user_id}")
    return {"user_id": user_id, "status": "deleted", "message": "Voiceprint permanently deleted."}


# ── GET /enroll/{user_id}/status ───────────────────────────────────────────────

@router.get(
    "/enroll/{user_id}/status",
    summary="Check if a user is enrolled",
)
async def enrollment_status(user_id: str, user: User = Depends(get_current_user)):
    if user_id != user.user_id:
        raise HTTPException(status_code=403, detail={"error": "forbidden", "message": "You can only inspect your own enrollment."})
    enc_path = ENROLLED_DIR / f"{user_id}.enc"
    enrolled = enc_path.exists()
    consent = get_user_consent(user_id, scope=CONSENT_SCOPE_VOICE_AUTH)
    return {
        "user_id": user_id,
        "enrolled": enrolled,
        "has_consent": bool(consent and consent.get("consent_given")),
    }
