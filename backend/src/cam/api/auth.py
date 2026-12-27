"""Optional single-user token authentication with a signed session cookie."""

from __future__ import annotations

import hashlib
import hmac

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

router = APIRouter(prefix="/api/auth", tags=["auth"])
SESSION_COOKIE = "pycam_session"


class LoginRequest(BaseModel):
    token: str


def session_value(token):
    return hmac.new(token.encode("utf-8"), b"pycam-session-v1",
                     hashlib.sha256).hexdigest()


def is_authenticated(cookies, settings):
    if not settings.auth_required:
        return True
    supplied = cookies.get(SESSION_COOKIE) if cookies else None
    if not supplied:
        return False
    return hmac.compare_digest(supplied, session_value(settings.auth_token))


@router.get("/status")
def auth_status(request: Request):
    settings = request.app.state.settings
    return {
        "auth_required": settings.auth_required,
        "authenticated": is_authenticated(request.cookies, settings),
    }


@router.post("/session")
def create_session(payload: LoginRequest, request: Request, response: Response):
    settings = request.app.state.settings
    if not settings.auth_required:
        return {"authenticated": True, "auth_required": False}
    if not hmac.compare_digest(payload.token, settings.auth_token):
        raise HTTPException(status_code=401, detail="Invalid access token")
    response.set_cookie(
        SESSION_COOKIE, session_value(settings.auth_token),
        httponly=True, samesite="strict", secure=settings.cookie_secure,
        max_age=30 * 24 * 3600, path="/")
    return {"authenticated": True, "auth_required": True}


@router.delete("/session", status_code=204)
def delete_session(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return None
