"""First-run administrator initialization endpoints guarded by SetupToken."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from ...config import load_config
from ...config_codec import workflow_config_to_dict
from ...db.models import utc_now
from ...errors import ConfigError
from ...security.auth import (
    SESSION_COOKIE_NAME,
    generate_csrf_token,
    generate_session_token,
    hash_password,
)
from ...security.ratelimit import extract_client_ip, is_https_request
from ..deps import AppState, get_app_state
from ..schemas import SetupInitializeRequest

router = APIRouter(prefix="/api/v1/setup", tags=["setup"])
SESSION_TTL = timedelta(days=7)


@router.get("/status")
def setup_status(state: Annotated[AppState, Depends(get_app_state)]) -> dict[str, object]:
    initialized = state.repo.has_admin()
    has_legacy = bool(state.legacy_config_path and state.legacy_config_path.is_file())
    return {
        "initialized": initialized,
        "has_legacy_config": has_legacy,
        "setup_token_required": (not initialized) and state.setup_tokens.is_active,
    }


@router.post("/initialize")
def initialize_admin(
    payload: SetupInitializeRequest,
    request: Request,
    response: Response,
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    if state.repo.has_admin():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="管理员已初始化，不能重复执行",
        )
    client_ip = extract_client_ip(request, state.trusted_proxies)
    allowed, retry_after = state.auth_limiter.hit(f"setup:{client_ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"尝试过于频繁，请在 {retry_after} 秒后重试",
        )
    if state.setup_tokens.is_active and not state.setup_tokens.verify(payload.setup_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="初始化口令（setup_token）无效",
        )
    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="无效的 IANA 时区",
        ) from exc

    username = payload.username.strip()
    if not username:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="用户名不能为空",
        )

    password_hash = hash_password(payload.password)
    user = state.repo.create_admin(username=username, password_hash=password_hash)
    assert user.id is not None

    settings = state.repo.get_settings()
    state.repo.update_settings(
        timezone=payload.timezone,
        step_timeout=settings.step_timeout,
        run_retention_days=settings.run_retention_days,
        run_retention_max=settings.run_retention_max,
    )

    imported_count = 0
    if (
        payload.import_legacy_config
        and state.legacy_config_path
        and state.legacy_config_path.is_file()
    ):
        try:
            legacy = load_config(state.legacy_config_path)
            state.repo.replace_all_workflows(
                [workflow_config_to_dict(wf) for wf in legacy.workflows],
                timezone=legacy.app.timezone,
                step_timeout=legacy.app.step_timeout,
            )
            imported_count = len(legacy.workflows)
        except (ConfigError, OSError):
            imported_count = 0

    state.setup_tokens.clear()
    state.auth_limiter.reset(f"setup:{client_ip}")
    state.scheduler.notify_config_changed()

    raw_token, token_hash = generate_session_token()
    csrf_token = generate_csrf_token()
    state.repo.create_session(
        user_id=user.id,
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
    return {
        "username": user.username,
        "totp_enabled": user.totp_enabled,
        "csrf_token": csrf_token,
        "imported_workflows": imported_count,
    }
