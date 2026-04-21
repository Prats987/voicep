"""
JWT-protected transaction endpoints that reuse the existing voice payment pipeline.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from models.schemas import PayConfirmResponse, PayStartResponse, TransactionListResponse
from models.user import User
from routers.deps import get_current_user
from routers.payment import pay_confirm, pay_start
from services.session_store import session_store
from services.transaction_logger import load_transactions

router = APIRouter()


@router.post(
    "/transaction/initiate",
    response_model=PayStartResponse,
    summary="Start payment (JWT) — same pipeline as /pay/start",
)
async def transaction_initiate(
    user: User = Depends(get_current_user),
    audio: Optional[UploadFile] = File(None),
    lang_hint: Optional[str] = Form(None),
):
    return await pay_start(
        audio=audio,
        wake_token=None,
        lang_hint=lang_hint,
        user=user,
    )


@router.post(
    "/transaction/confirm",
    response_model=PayConfirmResponse,
    summary="Confirm payment (JWT) — phrase + execution, same as /pay/confirm",
)
async def transaction_confirm(
    user: User = Depends(get_current_user),
    audio: UploadFile = File(...),
    session_id: str = Form(...),
):
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "session_invalid",
                "message": "Session not found or expired. Please start again.",
            },
        )
    if session.user_id != user.user_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "forbidden", "message": "This session belongs to another user."},
        )
    return await pay_confirm(audio=audio, session_id=session_id, user=user)


@router.get(
    "/transaction/history",
    response_model=TransactionListResponse,
    summary="Transaction history for the authenticated user",
)
async def transaction_history(user: User = Depends(get_current_user)):
    txns = load_transactions(user.user_id)
    return TransactionListResponse(user_id=user.user_id, transactions=txns, count=len(txns))
