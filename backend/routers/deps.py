"""Shared FastAPI dependencies (JWT user extraction)."""

from __future__ import annotations

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from models.user import User
from services.auth_store import auth_store
from services.jwt_tokens import decode_access_token

security = HTTPBearer(auto_error=True)


async def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    token = creds.credentials
    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=401,
            detail={"error": "invalid_token", "message": "Token is invalid or expired."},
        ) from None

    user_id = str(payload.get("sub", ""))
    if not user_id:
        raise HTTPException(status_code=401, detail={"error": "invalid_token"})

    user = auth_store.get_by_id(user_id)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={"error": "user_not_found", "message": "User no longer exists."},
        )
    return user
