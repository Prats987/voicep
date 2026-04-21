"""Pydantic schemas for OTP registration and JWT responses."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    mobile: str = Field(..., json_schema_extra={"example": "+919876543210"})


class LoginRequest(BaseModel):
    mobile: str = Field(..., json_schema_extra={"example": "+919876543210"})


class LoginChallengeRequest(BaseModel):
    mobile: str = Field(..., json_schema_extra={"example": "+919876543210"})
    otp: str = Field(..., min_length=4, max_length=8)
    lang: str = Field("en", json_schema_extra={"example": "en", "description": "Challenge language code"})


class OTPVerifyRequest(BaseModel):
    mobile: str
    otp: str = Field(..., min_length=4, max_length=8)


class RegisterResponse(BaseModel):
    mobile: str
    message: str
    expires_in_seconds: int


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user_id: str
    mobile: str


class LoginChallengeResponse(BaseModel):
    challenge_id: str
    phrase: str
    lang: str
    expires_in_seconds: int
    message: str


class UserProfileResponse(BaseModel):
    user_id: str
    mobile: str
