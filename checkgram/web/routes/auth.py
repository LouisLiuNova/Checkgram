"""Administrator authentication routes (password, TOTP 2FA, logout, me)."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from ...db.models import utc_now
from ...security.auth import (
    SESSION_COOKIE_NAME,
    consume_recovery_code,
    generate_csrf_token,
    generate_session_token,
    verify_password,
    verify_totp_code,
)
from ...security.crypto import CryptoError
from ...security.ratelimit import extract_client_ip, is_https_request
from ..deps import AppState, AuthContext, get_app_state, require_admin
from ..schemas import LoginRequest, LoginTotpRequest

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
SESSION_TTL = timedelta(days=7)


def _issue_session(
    *,
    request: Request,
    response: Response,
    state: AppState,
    user_id: int,
    client_ip: str,
) -> str:
    raw_token, token_hash = generate_session_token()
    csrf_token = generate_csrf_token()
    state.repo.create_session(
        user_id=user_id,
        token_hash=token_hash,
        csrf_token=csrf_token,
        expires_at=utc_now() + SESSION_TTL,
        ip_hint=client_ip,
        user_agent=request.headers.get("user-agent", ""),
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request, state.trusted_proxies, public_url=state.public_url),
        max_age=int(SESSION_TTL.total_seconds()),
        path="/",
    )
    return csrf_token


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    client_ip = extract_client_ip(request, state.trusted_proxies)
    allowed, retry_after = state.login_limiter.hit(f"login:{client_ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"登录尝试过于频繁，请在 {retry_after} 秒后重试",
        )
    user = state.repo.get_admin_by_username(payload.username.strip())
    if user is None or user.id is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )
    state.login_limiter.reset(f"login:{client_ip}")
    if user.totp_enabled and user.totp_secret_enc:
        challenge_token = state.challenge_store.issue(user.id)
        return {
            "status": "totp_required",
            "challenge_token": challenge_token,
        }
    csrf_token = _issue_session(
        request=request,
        response=response,
        state=state,
        user_id=user.id,
        client_ip=client_ip,
    )
    return {
        "status": "authenticated",
        "username": user.username,
        "totp_enabled": user.totp_enabled,
        "csrf_token": csrf_token,
    }


@router.post("/login/totp")
def login_totp(
    payload: LoginTotpRequest,
    request: Request,
    response: Response,
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    client_ip = extract_client_ip(request, state.trusted_proxies)
    allowed, retry_after = state.login_limiter.hit(f"totp:{client_ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"验证尝试过于频繁，请在 {retry_after} 秒后重试",
        )
    user_id = state.challenge_store.peek_user_id(payload.challenge_token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="2FA 验证会话已过期，请重新登录",
        )
    user = state.repo.get_admin_by_id(user_id)
    if user is None or user.id is None or not user.totp_secret_enc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="账户 2FA 状态异常",
        )
    try:
        secret = state.secret_box.decrypt(user.totp_secret_enc)
    except CryptoError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="无法解密 2FA 密钥",
        ) from exc

    verified = verify_totp_code(secret, payload.code)
    used_recovery = False
    if not verified:
        hashed_codes: list[str] = json.loads(user.recovery_codes_hash_json or "[]")
        matched, remaining = consume_recovery_code(payload.code, hashed_codes)
        if matched:
            verified = True
            used_recovery = True
            state.repo.update_admin_totp(
                user.id,
                totp_secret_enc=user.totp_secret_enc,
                totp_enabled=True,
                recovery_codes_hashes=remaining,
            )

    if not verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="动态验证码或恢复码错误",
        )

    state.challenge_store.consume(payload.challenge_token)
    state.login_limiter.reset(f"totp:{client_ip}")
    csrf_token = _issue_session(
        request=request,
        response=response,
        state=state,
        user_id=user.id,
        client_ip=client_ip,
    )
    return {
        "status": "authenticated",
        "username": user.username,
        "totp_enabled": user.totp_enabled,
        "used_recovery_code": used_recovery,
        "csrf_token": csrf_token,
    }


@router.post("/logout")
def logout(
    response: Response,
    auth: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, bool]:
    state.repo.revoke_session(auth.session.id, user_id=auth.user.id)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(auth: Annotated[AuthContext, Depends(require_admin)]) -> dict[str, object]:
    recovery_hashes: list[str] = json.loads(auth.user.recovery_codes_hash_json or "[]")
    return {
        "username": auth.user.username,
        "totp_enabled": auth.user.totp_enabled,
        "recovery_codes_remaining": len(recovery_hashes),
        "csrf_token": auth.session.csrf_token,
        "session_id": auth.session.id,
    }
