"""Administrator password, TOTP 2FA, and active session management routes."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from ...security.auth import (
    build_totp_uri,
    consume_recovery_code,
    generate_recovery_codes,
    generate_totp_secret,
    hash_password,
    verify_password,
    verify_totp_code,
)
from ...security.crypto import CryptoError
from ..deps import AppState, AuthContext, get_app_state, require_admin
from ..schemas import ChangePasswordRequest, TotpDisableRequest, TotpEnableRequest

router = APIRouter(prefix="/api/v1/security", tags=["security"])


@router.post("/password")
def change_password(
    payload: ChangePasswordRequest,
    auth: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    if auth.user.id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="管理员信息异常")
    if not verify_password(payload.current_password, auth.user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="当前密码不正确")
    new_hash = hash_password(payload.new_password)
    state.repo.update_admin_password(auth.user.id, new_hash)
    revoked = 0
    if payload.revoke_other_sessions:
        revoked = state.repo.revoke_all_sessions(auth.user.id, except_session_id=auth.session.id)
    return {"ok": True, "revoked_other_sessions": revoked}


@router.post("/totp/setup")
def setup_totp(auth: Annotated[AuthContext, Depends(require_admin)]) -> dict[str, str]:
    secret = generate_totp_secret()
    uri = build_totp_uri(secret, auth.user.username)
    return {"secret": secret, "otpauth_uri": uri}


@router.post("/totp/enable")
def enable_totp(
    payload: TotpEnableRequest,
    auth: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    if auth.user.id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="管理员信息异常")
    if not verify_totp_code(payload.secret, payload.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="动态验证码错误，请核对设备时间后重试",
        )
    secret_enc = state.secret_box.encrypt(payload.secret)
    plain_codes, hashed_codes = generate_recovery_codes(8)
    state.repo.update_admin_totp(
        auth.user.id,
        totp_secret_enc=secret_enc,
        totp_enabled=True,
        recovery_codes_hashes=hashed_codes,
    )
    return {"enabled": True, "recovery_codes": plain_codes}


@router.post("/totp/disable")
def disable_totp(
    payload: TotpDisableRequest,
    auth: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, bool]:
    if auth.user.id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="管理员信息异常")
    if not verify_password(payload.password, auth.user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="密码错误")
    if not auth.user.totp_enabled or not auth.user.totp_secret_enc:
        return {"enabled": False}
    try:
        secret = state.secret_box.decrypt(auth.user.totp_secret_enc)
    except CryptoError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="无法解密 2FA 密钥",
        ) from exc
    valid = verify_totp_code(secret, payload.code)
    if not valid:
        hashed_codes: list[str] = json.loads(auth.user.recovery_codes_hash_json or "[]")
        valid, _ = consume_recovery_code(payload.code, hashed_codes)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="动态验证码或恢复码错误",
        )
    state.repo.update_admin_totp(
        auth.user.id,
        totp_secret_enc=None,
        totp_enabled=False,
        recovery_codes_hashes=[],
    )
    return {"enabled": False}


@router.get("/sessions")
def list_sessions(
    auth: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> list[dict[str, object]]:
    if auth.user.id is None:
        return []
    sessions = state.repo.list_active_sessions(auth.user.id)
    return [
        {
            "id": item.id,
            "is_current": item.id == auth.session.id,
            "ip_hint": item.ip_hint,
            "user_agent": item.user_agent,
            "created_at": item.created_at.isoformat(),
            "last_seen_at": item.last_seen_at.isoformat(),
            "expires_at": item.expires_at.isoformat(),
        }
        for item in sessions
    ]


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: str,
    auth: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, bool]:
    ok = state.repo.revoke_session(session_id, user_id=auth.user.id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
    return {"ok": True}


@router.delete("/sessions")
def revoke_other_sessions(
    auth: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, int]:
    if auth.user.id is None:
        return {"revoked": 0}
    revoked = state.repo.revoke_all_sessions(auth.user.id, except_session_id=auth.session.id)
    return {"revoked": revoked}
